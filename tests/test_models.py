"""Solver invariants on small random instances (PROJECT_SPEC §7)."""
import itertools

import numpy as np
import pytest

from src.models import greedy, milp
from src.models.local_search import local_search, local_search_best
from src.models.synthetic import random_small


def brute_force(inst, budget, lam):
    best = (0.0, [])  # the empty set is always feasible
    for k in range(1, inst.n_rules + 1):
        for sel in itertools.combinations(range(inst.n_rules), k):
            if inst.cost(sel) <= budget + 1e-9:
                v = inst.objective(sel, lam)
                if v > best[0] + 1e-12:
                    best = (v, list(sel))
    return best


def official_score(inst, sel):
    """TPR − FPR averaged over categories, computed directly from counts (independent of the weights)."""
    cov = inst.covered(sel)
    scores = []
    for c in range(len(inst.categories)):
        pos = (inst.case_cat == c) & inst.case_real
        neg = (inst.case_cat == c) & ~inst.case_real
        scores.append(cov[pos].mean() - cov[neg].mean())
    return float(np.mean(scores))


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("lam", [0.0, 1.0, 2.0])
@pytest.mark.parametrize("n_requires", [0, 3])
def test_milp_equals_brute_force(seed, lam, n_requires):
    inst = random_small(n_rules=9, seed=seed, n_requires=n_requires)
    budget = 0.5 * inst.full_cost()
    best, _ = brute_force(inst, budget, lam)
    sol = milp.solve(inst, budget, lam)
    assert sol.cost <= budget + 1e-6
    assert sol.objective == pytest.approx(best, abs=1e-9)


@pytest.mark.parametrize("seed", range(15))
@pytest.mark.parametrize("frac", [0.25, 0.5, 1.0])
def test_greedy_le_milp_le_lp(seed, frac):
    inst = random_small(n_rules=25, n_cases=120, seed=100 + seed, n_requires=seed % 4)
    budget = frac * inst.full_cost()
    opt = milp.solve(inst, budget, 1.0)
    lp = milp.solve(inst, budget, 1.0, relax=True)
    for heur in (greedy.greedy, greedy.greedy_singleton, greedy.greedy_bundle):
        h = heur(inst, budget, 1.0)
        assert h.cost <= budget + 1e-6
        assert h.objective <= opt.objective + 1e-9
    assert opt.objective <= lp.lp_value + 1e-6


@pytest.mark.parametrize("seed", range(5))
def test_objective_is_official_score(seed):
    inst = random_small(n_rules=12, seed=200 + seed)
    rng = np.random.default_rng(seed)
    for _ in range(20):
        sel = list(np.flatnonzero(rng.random(inst.n_rules) < 0.5))
        assert inst.objective(sel, 1.0) == pytest.approx(official_score(inst, sel), abs=1e-12)


def test_restrict_cases_reweights():
    inst = random_small(n_rules=10, n_cases=80, seed=7)
    # keep every other case, plus the first cases (one positive and one negative per category)
    mask = (np.arange(inst.n_cases) % 2 == 0) | (np.arange(inst.n_cases) < 2 * len(inst.categories))
    sub = inst.restrict_cases(mask)
    sel = [0, 3, 5]
    assert sub.objective(sel, 1.0) == pytest.approx(official_score(sub, sel), abs=1e-12)


def test_prerequisite_semantics():
    inst = random_small(n_rules=6, seed=3)
    inst.requires[4] = [1]
    assert not inst.covered([4]).any()           # r4 reports nothing without r1
    assert inst.closure(4) == [4, 1]
    assert inst.covered([4, 1])[inst.fires[4]].all()


@pytest.mark.parametrize("seed", range(6))
def test_warm_start_never_worse_than_start(seed):
    inst = random_small(n_rules=25, n_cases=120, seed=300 + seed, n_requires=seed % 3)
    budget = 0.5 * inst.full_cost()
    g = greedy.greedy_bundle(inst, budget, 1.0)
    opt = milp.solve(inst, budget, 1.0)
    warm = milp.solve(inst, budget, 1.0, warm_start=g.selected)
    assert warm.objective >= g.objective - 1e-9
    assert warm.objective == pytest.approx(opt.objective, abs=1e-9)
    tiny = milp.solve(inst, budget, 1.0, warm_start=g.selected, time_limit=1e-3)  # stops at once
    assert tiny.objective >= g.objective - 1e-9


def _closed(inst, sel):
    return all(q in sel for r in sel for q in inst.requires[r])


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize("frac", [0.25, 0.5, 1.0])
def test_local_search_feasible_and_local_optimum(seed, frac):
    inst = random_small(n_rules=20, n_cases=100, seed=400 + seed, n_requires=seed % 4)
    budget = frac * inst.full_cost()
    opt = milp.solve(inst, budget, 1.0)
    for start in ([], greedy.greedy(inst, budget, 1.0).selected):
        s = local_search(inst, budget, 1.0, start=start)
        sel = set(s.selected)
        assert s.cost <= budget + 1e-6 and _closed(inst, sel)
        assert s.objective <= opt.objective + 1e-9
        f, c = inst.objective(sel), inst.cost(sel)
        for r in range(inst.n_rules):  # no single add or drop move improves (f, -cost)
            if r in sel:
                t = sel - {r} - {q for q in sel if r in inst.closure(q)}
            else:
                t = sel | set(inst.closure(r))
            if inst.cost(t) <= budget + 1e-9:
                g = inst.objective(t)
                assert g <= f + 1e-12 and not (abs(g - f) <= 1e-12 and inst.cost(t) < c - 1e-9)
    best = local_search_best(inst, budget, 1.0)
    assert best.objective >= greedy.greedy(inst, budget, 1.0).objective - 1e-12


@pytest.mark.parametrize("seed", range(5))
def test_tie_break_does_not_change_score(seed):
    inst = random_small(n_rules=12, seed=500 + seed, n_requires=2)
    for frac in (0.3, 0.6, 1.0):
        b = frac * inst.full_cost()
        assert milp.solve(inst, b, 1.0).objective == pytest.approx(
            milp.solve(inst, b, 1.0, tie_break=False).objective, abs=1e-9)


@pytest.mark.parametrize("seed", range(4))
def test_eps_constraint_front_equals_brute_force(seed):
    """The iterative ε-constraint loop of E2 gives exactly the brute-force Pareto front (TPR max, FPR min)."""
    inst = random_small(n_rules=9, seed=700 + seed, n_requires=2)
    budget = inst.full_cost()
    pts = {tuple(np.round(inst.tpr_fpr(s), 9)) for k in range(inst.n_rules + 1)
           for s in itertools.combinations(range(inst.n_rules), k)}
    front = {p for p in pts if not any(q[0] >= p[0] and q[1] <= p[1] and q != p for q in pts)}
    found, eps, prev = set(), inst.tpr_fpr(range(inst.n_rules))[1] + 1e-6, np.inf
    while eps >= 0:
        sol = milp.solve(inst, budget, lam=0.0, fpr_cap=float(eps))
        tpr, fpr = inst.tpr_fpr(sol.selected)
        assert fpr <= eps + 1e-9 and fpr < prev
        found.add(tuple(np.round((tpr, fpr), 9)))
        prev, eps = fpr, fpr - 1e-6
    assert found == front
