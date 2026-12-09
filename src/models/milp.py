"""Exact MILP (PROJECT_SPEC §4) and its LP relaxation, solved with HiGHS (highspy; default options, the
relative MIP gap 1e-4 and the time limit are set explicitly).

Variables, in this order:  x_r (rules) | w_g (engine groups) | u_t (tools) | y_i (positives that some
rule fires on) | z_j (negatives that some rule fires on; only when λ > 0).
Cases no rule fires on have no variable: they can never be covered.

    max  Σ_i w_i y_i − λ Σ_j w_j z_j
    s.t. y_i − Σ_{r∈R(i)} x_r ≤ 0           coverage
         x_r − z_j ≤ 0     (r ∈ R(j))         a fired negative is a false positive
         x_r − w_{g(r)} ≤ 0                   rule needs its engine group
         w_g − u_{t(g)} ≤ 0                   engine needs its tool
         x_r − x_q ≤ 0     (q ∈ requires(r))  prerequisite (measured: a unit that reports only with q)
         Σ a_t u_t + Σ b_g w_g + Σ c_r x_r ≤ B
x, w, u binary; y, z ∈ [0, 1] (integral at an optimum, see the paper).
Warm start (solve(..., warm_start=S)): a feasible rule set, e.g. the greedy solution, is given to HiGHS
as the first incumbent, so the MILP can never return anything worse than it, even at the time limit.
Ties are broken lexicographically (tie_break=True, the default): stage 1 maximizes the score alone; if it
is solved to optimality, stage 2 minimizes the scan time plus RULE_SEC per rule (for the ε-constraint
version, max TPR s.t. FPR ≤ ε, it minimizes the FPR instead, which makes each point Pareto-optimal) (fewer rules among sets of
equal time; some fitted rule costs are 0) subject to score ≥ stage-1 score − SCORE_TOL, started from the
stage-1 solution. A tie-breaking term inside a single objective is avoided on purpose: two selections can
differ in score by less than any useful ε·B (3.6e-6 < 1e-7·221 on the Benchmark), and coefficients near
HiGHS's tolerances (1e-9) made the solver return a wrong optimum in a test. Bound, gap and node count are
those of stage 1; the runtime is the total.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import highspy
from scipy.sparse import coo_matrix, csr_matrix, vstack

from .instance import Instance

MIP_REL_GAP = 1e-4  # HiGHS default, set explicitly
SCORE_TOL = 1e-9    # stage 2 may lose at most this much score (plus HiGHS's feasibility tolerance)
RULE_SEC = 1e-3     # stage 2: one millisecond per rule
FPR_ROW_SCALE = 1e3  # ε-row in units of 1e-3 FPR: HiGHS accepts a row violation of 1e-6 (its
                     # mip_feasibility_tolerance), which would otherwise be an FPR error of 1e-6


@dataclass
class Solution:
    method: str
    selected: list[int]
    objective: float          # f(S) without the ε term
    cost: float
    runtime_sec: float
    bound: float | None = None        # dual bound (MILP) or LP value
    gap: float | None = None
    nodes: int | None = None
    status: str = ""
    lp_value: float | None = None     # for the LP relaxation: its optimal value


def _build(inst: Instance, budget: float, lam: float, fpr_cap: float | None = None):
    R, G, T = inst.n_rules, len(inst.groups), len(inst.tools)
    pos = [i for i in range(inst.n_cases) if inst.case_real[i] and inst.fired_by[i]]
    need_z = lam > 0 or fpr_cap is not None
    neg = [j for j in range(inst.n_cases) if not inst.case_real[j] and inst.fired_by[j]] if need_z else []
    ox, ow, ou, oy = 0, R, R + G, R + G + T
    oz = oy + len(pos)
    n = oz + len(neg)

    c = np.zeros(n)
    c[oy:oy + len(pos)] = -inst.weight[pos]
    c[oz:oz + len(neg)] = lam * inst.weight[neg]

    rows, cols, vals, ub = [], [], [], []
    k = 0
    for a, i in enumerate(pos):                       # y_i - Σ x_r <= 0
        rows += [k]; cols += [oy + a]; vals += [1.0]
        for r in inst.fired_by[i]:
            rows += [k]; cols += [ox + r]; vals += [-1.0]
        ub.append(0.0); k += 1
    for b, j in enumerate(neg):                       # x_r - z_j <= 0
        for r in inst.fired_by[j]:
            rows += [k, k]; cols += [ox + r, oz + b]; vals += [1.0, -1.0]
            ub.append(0.0); k += 1
    for r in range(R):                                # x_r - w_g <= 0
        rows += [k, k]; cols += [ox + r, ow + inst.rule_group[r]]; vals += [1.0, -1.0]
        ub.append(0.0); k += 1
    for g in range(G):                                # w_g - u_t <= 0
        rows += [k, k]; cols += [ow + g, ou + inst.group_tool[g]]; vals += [1.0, -1.0]
        ub.append(0.0); k += 1
    for r in range(R):                                # x_r - x_q <= 0: prerequisite q of r
        for q in inst.requires[r]:
            rows += [k, k]; cols += [ox + r, ox + q]; vals += [1.0, -1.0]
            ub.append(0.0); k += 1
    for r in range(R):                                # budget
        rows += [k]; cols += [ox + r]; vals += [inst.rule_cost[r]]
    for g in range(G):
        rows += [k]; cols += [ow + g]; vals += [inst.group_cost[g]]
    for t in range(T):
        rows += [k]; cols += [ou + t]; vals += [inst.tool_cost[t]]
    ub.append(budget); k += 1
    if fpr_cap is not None:                           # ε-constraint: Σ w_j z_j <= ε (category-averaged FPR)
        for b, j in enumerate(neg):
            rows += [k]; cols += [oz + b]; vals += [FPR_ROW_SCALE * inst.weight[j]]
        ub.append(FPR_ROW_SCALE * fpr_cap); k += 1

    A = coo_matrix((vals, (rows, cols)), shape=(k, n)).tocsr()
    integrality = np.zeros(n)
    integrality[: R + G + T] = 1
    return c, A, np.array(ub), integrality, ox, (ow, ou, oy, oz, pos, neg)


def _start_vector(inst: Instance, sel, n, offsets, ox):
    """Full variable vector (x, w, u, y, z) of a rule set."""
    ow, ou, oy, oz, pos, neg = offsets
    v = np.zeros(n)
    sel = sorted(set(sel))
    cov = inst.covered(sel)
    for r in sel:
        v[ox + r] = 1.0
        v[ow + inst.rule_group[r]] = 1.0
        v[ou + inst.rule_tool[r]] = 1.0
    for a, i in enumerate(pos):
        v[oy + a] = float(cov[i])
    for b, j in enumerate(neg):  # z_j >= x_r for every selected r firing on j (prerequisites aside)
        v[oz + b] = float(any(r in sel for r in inst.fired_by[j]))
    return v


def _highs(c, A, ub, integrality, relax, time_limit):
    lp = highspy.HighsLp()
    lp.num_col_, lp.num_row_ = A.shape[1], A.shape[0]
    lp.col_cost_ = c
    lp.col_lower_, lp.col_upper_ = np.zeros(A.shape[1]), np.ones(A.shape[1])
    lp.row_lower_, lp.row_upper_ = np.full(A.shape[0], -highspy.kHighsInf), ub
    lp.a_matrix_.format_ = highspy.MatrixFormat.kRowwise
    lp.a_matrix_.start_, lp.a_matrix_.index_, lp.a_matrix_.value_ = A.indptr, A.indices, A.data
    lp.a_matrix_.num_row_, lp.a_matrix_.num_col_ = A.shape
    if not relax:
        lp.integrality_ = [highspy.HighsVarType.kInteger if t else highspy.HighsVarType.kContinuous
                           for t in integrality]
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("mip_rel_gap", MIP_REL_GAP)
    if time_limit is not None:
        h.setOptionValue("time_limit", float(time_limit))
    h.passModel(lp)
    return h


def _cheapest_of_equal_score(inst, c, A, ub, integrality, ox, offsets, sol1, time_limit, min_fpr=False):
    """Stage 2: min cost + RULE_SEC·|S| s.t. stage-1 objective ≤ its optimum + SCORE_TOL (it is minimized).
    min_fpr (ε-constraint): minimize the FPR instead, so that every point is Pareto-optimal, not only weakly."""
    ow, ou, oz, neg = offsets[0], offsets[1], offsets[3], offsets[5]
    R, G, T = inst.n_rules, len(inst.groups), len(inst.tools)
    v1 = np.asarray(sol1.col_value)
    c2 = np.zeros_like(c)
    if min_fpr:
        c2[oz:oz + len(neg)] = inst.weight[neg]
    else:
        c2[ox:ox + R] = inst.rule_cost + RULE_SEC
        c2[ow:ow + G] = inst.group_cost
        c2[ou:ou + T] = inst.tool_cost
    A2 = vstack([A, csr_matrix(c.reshape(1, -1))]).tocsr()
    ub2 = np.append(ub, float(c @ v1) + SCORE_TOL)
    h = _highs(c2, A2, ub2, integrality, False, time_limit)
    start = highspy.HighsSolution()
    start.col_value = list(v1)
    start.value_valid = True
    h.setSolution(start)
    h.run()
    sol2 = h.getSolution()
    return sol2 if sol2.value_valid else sol1


def solve(inst: Instance, budget: float, lam: float = 1.0, relax: bool = False,
          time_limit: float | None = 300.0, fpr_cap: float | None = None, warm_start=None,
          tie_break: bool = True) -> Solution:
    """Maximize f(S) = TPR − λ·FPR under the budget; with fpr_cap (and λ = 0): max TPR s.t. FPR ≤ fpr_cap.
    warm_start: a feasible rule set given to HiGHS as the first incumbent (ignored for the LP)."""
    c, A, ub, integrality, ox, offsets = _build(inst, budget, lam, fpr_cap)
    h = _highs(c, A, ub, integrality, relax, time_limit)
    if warm_start is not None and not relax:
        sol = highspy.HighsSolution()
        sol.col_value = _start_vector(inst, warm_start, A.shape[1], offsets, ox)
        sol.value_valid = True
        h.setSolution(sol)
    t0 = time.perf_counter()
    h.run()
    status = h.modelStatusToString(h.getModelStatus())
    info = h.getInfo()
    sol = h.getSolution()
    if tie_break and not relax and status == "Optimal" and sol.value_valid:
        left = None if time_limit is None else max(time_limit - (time.perf_counter() - t0), 1.0)
        sol = _cheapest_of_equal_score(inst, c, A, ub, integrality, ox, offsets, sol, left, fpr_cap is not None)
    runtime = time.perf_counter() - t0
    name = "LP relaxation" if relax else ("MILP (greedy start)" if warm_start is not None else "MILP")
    if not sol.value_valid:
        return Solution(name, [], float("nan"), float("nan"), runtime, status=status)
    x = np.asarray(sol.col_value)[ox:ox + inst.n_rules]
    if relax:
        sel = [r for r in range(inst.n_rules) if x[r] > 1 - 1e-6]
        val = -info.objective_function_value
        return Solution(name, sel, inst.objective(sel, lam), inst.cost(sel), runtime,
                        bound=val, status=status, lp_value=val)
    sel = [r for r in range(inst.n_rules) if x[r] > 0.5]
    return Solution(name, sel, inst.objective(sel, lam), inst.cost(sel), runtime,
                    bound=-info.mip_dual_bound, gap=info.mip_gap, nodes=int(info.mip_node_count),
                    status=status)
