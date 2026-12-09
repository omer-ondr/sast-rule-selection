"""Shared helpers for the experiments: loading, budgets, one result row per solution."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.models import greedy, milp
from src.models.baselines import b4_filter
from src.models.instance import Instance, load
from src.models.local_search import local_search_best

RESULTS = Path("results")
TIME_LIMIT = 300.0  # seconds, MILP (PROJECT_SPEC §6)


def instance() -> Instance:
    return load("data/processed/instance.json")


def row(sol, inst: Instance, lam: float, **extra) -> dict:
    tpr, fpr = inst.tpr_fpr(sol.selected)
    tools = sorted({inst.tools[inst.rule_tool[r]] for r in sol.selected})
    return {
        **extra,
        "method": sol.method, "lam": lam,
        "objective": sol.objective, "score": tpr - fpr, "tpr": tpr, "fpr": fpr,
        "cost_sec": sol.cost, "n_rules": len(sol.selected), "tools": "+".join(tools),
        "runtime_sec": sol.runtime_sec, "bound": sol.bound, "gap": sol.gap, "nodes": sol.nodes,
        "lp_value": sol.lp_value, "status": sol.status,
        "selected": ";".join(inst.rules[r] for r in sol.selected),
    }


def optimizers(inst: Instance, budget: float, lam: float = 1.0, with_lp: bool = True):
    """MILP, LP relaxation (bound), the three greedy variants, local search and the B4 heuristic for one budget."""
    sols = [milp.solve(inst, budget, lam, time_limit=TIME_LIMIT)]
    if with_lp:
        sols.append(milp.solve(inst, budget, lam, relax=True))
    sols += [greedy.greedy(inst, budget, lam), greedy.greedy_singleton(inst, budget, lam),
             greedy.greedy_bundle(inst, budget, lam), local_search_best(inst, budget, lam),
             b4_filter(inst, budget, lam)]
    return sols


def save(df: pd.DataFrame, name: str):
    RESULTS.mkdir(exist_ok=True)
    df.to_csv(RESULTS / name, index=False)
    print(f"wrote results/{name} ({len(df)} rows)")


def stratified_split(inst: Instance, seed: int) -> np.ndarray:
    """Boolean train mask: half of the cases of every (category, real) stratum."""
    rng = np.random.default_rng(seed)
    train = np.zeros(inst.n_cases, dtype=bool)
    for c in range(len(inst.categories)):
        for real in (True, False):
            idx = np.flatnonzero((inst.case_cat == c) & (inst.case_real == real))
            rng.shuffle(idx)
            train[idx[: len(idx) // 2]] = True
    return train
