"""Exact MILP (PROJECT_SPEC §4) and its LP relaxation, solved with HiGHS (through scipy.optimize.milp).

Variables, in this order:  x_r (rules) | w_g (engine groups) | u_t (tools) | y_i (positives that some
rule fires on) | z_j (negatives that some rule fires on; only when λ > 0).
Cases no rule fires on have no variable: they can never be covered.

    max  Σ_i w_i y_i − λ Σ_j w_j z_j − ε·cost
    s.t. y_i − Σ_{r∈R(i)} x_r ≤ 0           coverage
         x_r − z_j ≤ 0     (r ∈ R(j))         a fired negative is a false positive
         x_r − w_{g(r)} ≤ 0                   rule needs its engine group
         w_g − u_{t(g)} ≤ 0                   engine needs its tool
         x_r − x_q ≤ 0     (q ∈ requires(r))  prerequisite (measured: a unit that reports only with q)
         Σ a_t u_t + Σ b_g w_g + Σ c_r x_r ≤ B
x, w, u binary; y, z ∈ [0, 1] (integral at an optimum, see the paper).
ε is a tiny tie-breaker that prefers the cheaper of two equally scoring rule sets; it is far smaller
than the smallest possible change of the score, so it never trades score for time.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from .instance import Instance

EPS_COST = 1e-7  # per second; smallest score step is ~3e-4 on the Benchmark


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
    c[ox:ox + R] = EPS_COST * inst.rule_cost
    c[ow:ow + G] = EPS_COST * inst.group_cost
    c[ou:ou + T] = EPS_COST * inst.tool_cost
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
            rows += [k]; cols += [oz + b]; vals += [inst.weight[j]]
        ub.append(fpr_cap); k += 1

    A = coo_matrix((vals, (rows, cols)), shape=(k, n)).tocsr()
    integrality = np.zeros(n)
    integrality[: R + G + T] = 1
    return c, A, np.array(ub), integrality, ox


def solve(inst: Instance, budget: float, lam: float = 1.0, relax: bool = False,
          time_limit: float | None = 300.0, fpr_cap: float | None = None) -> Solution:
    """Maximize f(S) = TPR − λ·FPR under the budget; with fpr_cap (and λ = 0): max TPR s.t. FPR ≤ fpr_cap."""
    c, A, ub, integrality, ox = _build(inst, budget, lam, fpr_cap)
    opts = {"disp": False}
    if time_limit is not None:
        opts["time_limit"] = time_limit
    t0 = time.perf_counter()
    res = milp(c, constraints=LinearConstraint(A, -np.inf, ub), bounds=Bounds(0, 1),
               integrality=np.zeros_like(integrality) if relax else integrality, options=opts)
    runtime = time.perf_counter() - t0
    if res.x is None:
        return Solution("LP" if relax else "MILP", [], float("nan"), float("nan"), runtime, status=res.message)
    x = res.x[ox:ox + inst.n_rules]
    if relax:
        sel = [r for r in range(inst.n_rules) if x[r] > 1 - 1e-6]
        return Solution("LP relaxation", sel, inst.objective(sel, lam), inst.cost(sel), runtime,
                        bound=-res.fun, status=res.message, lp_value=-res.fun)
    sel = [r for r in range(inst.n_rules) if x[r] > 0.5]
    bound = -getattr(res, "mip_dual_bound", np.nan) if getattr(res, "mip_dual_bound", None) is not None else None
    return Solution("MILP", sel, inst.objective(sel, lam), inst.cost(sel), runtime, bound=bound,
                    gap=getattr(res, "mip_gap", None), nodes=getattr(res, "mip_node_count", None),
                    status=res.message)
