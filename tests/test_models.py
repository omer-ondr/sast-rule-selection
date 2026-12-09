"""Solver invariants on small random instances (PROJECT_SPEC §7)."""
import itertools

import numpy as np
import pytest

from src.models import greedy, milp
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
