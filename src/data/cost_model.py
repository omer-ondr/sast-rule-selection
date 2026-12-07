"""Scan-time cost models fitted on the measurements of src/data/measure_costs.py (PROJECT_SPEC §3.1).

For a non-empty set S of enabled units of tool t:

    M0 (additive, from solo runs):  T(S) = a_t + Σ_{r∈S} c_r,    a_t = median(empty), c_r = median(solo_r) - a_t
    M1 (fitted, no groups):         T(S) = a_t + Σ_{r∈S} c_r                         (NNLS on train runs)
    M2 (fitted, engine groups):     T(S) = a_t + Σ_g b_g [S∩g ≠ ∅] + Σ_{r∈S} c_r      (NNLS on train runs)

CodeQL also pays for its database: its median build time is added to a_t (database runs are separate).
Models are compared on the held-out random subsets ("test" split).
"""
from __future__ import annotations

import gzip
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import nnls

from .runner import semgrep_rule_file

COSTS = Path("data/raw/costs")
TAINT_ENGINE = "com.h3xstream.findsecbugs.taintanalysis.TaintDataflowEngine"


# --- engine groups --------------------------------------------------------------------------------
def engine_groups(tool: str, units: list[str], runs: pd.DataFrame) -> dict[str, str]:
    """unit -> engine group name, taken from the tools' own metadata (see PROJECT_SPEC §3.1)."""
    if tool == "semgrep":
        def g(rule):
            text = semgrep_rule_file(rule).read_text()
            return "semgrep:taint" if re.search(r"^\s*mode:\s*taint\b", text, re.M) else "semgrep:search"
        return {u: g(u) for u in units}
    if tool == "codeql":
        with gzip.open("data/raw/codeql/all.sarif.gz") as f:
            sarif = json.load(f)
        t = sarif["runs"][0]["tool"]
        rules = t["driver"].get("rules", []) + [r for e in t.get("extensions", []) for r in e.get("rules", [])]
        kind = {r["id"]: r.get("properties", {}).get("kind") for r in rules}
        return {u: "codeql:dataflow" if kind.get(u) == "path-problem" else "codeql:local" for u in units}
    if tool == "spotbugs":
        solo = runs[(runs.kind == "solo") & (runs.engines.fillna("") != "")]
        uses_taint = {r.units: TAINT_ENGINE in r.engines.split(";") for r in solo.itertuples()}
        return {u: "spotbugs:taint" if uses_taint.get(u) else "spotbugs:other" for u in units}
    raise ValueError(tool)


# --- model ----------------------------------------------------------------------------------------
@dataclass
class CostModel:
    name: str
    tool: str
    fixed: float                                         # a_t (incl. CodeQL database for codeql)
    group_cost: dict[str, float] = field(default_factory=dict)
    unit_cost: dict[str, float] = field(default_factory=dict)
    unit_group: dict[str, str] = field(default_factory=dict)

    def predict(self, units) -> float:
        units = list(units)
        if not units:
            return 0.0
        groups = {self.unit_group[u] for u in units}
        return (self.fixed + sum(self.group_cost.get(g, 0.0) for g in groups)
                + sum(self.unit_cost[u] for u in units))


def _split_units(s):
    return [u for u in str(s).split(";") if u and u != "nan"]


def load_runs(tool: str) -> pd.DataFrame:
    runs = pd.read_csv(COSTS / f"{tool}_runs.csv", dtype={"units": str, "split": str, "engines": str})
    runs["unit_list"] = runs["units"].map(_split_units)
    return runs


def _database_time(runs):
    db = runs[runs.kind == "database"].wall_sec
    return float(db.median()) if len(db) else 0.0


def fit_m0(tool, runs, units, groups) -> CostModel:
    a = float(runs[runs.kind == "empty"].wall_sec.median())
    solo = runs[runs.kind == "solo"].groupby("units").wall_sec.median()
    c = {u: max(0.0, float(solo[u]) - a) for u in units}
    return CostModel("M0 additive (solo)", tool, a + _database_time(runs), {}, c,
                     {u: groups[u] for u in units})


def _train(runs):
    return runs[(runs.n_units > 0) & runs.kind.isin(["solo", "subset", "full"])
                & (runs.split.fillna("") != "test")]


def fit_nnls(tool, runs, units, groups, with_groups: bool) -> CostModel:
    train = _train(runs)
    gnames = sorted(set(groups.values())) if with_groups else []
    cols = ["__fixed__"] + gnames + units
    X = np.zeros((len(train), len(cols)))
    for i, ul in enumerate(train.unit_list):
        X[i, 0] = 1.0
        for g in {groups[u] for u in ul} if with_groups else ():
            X[i, 1 + gnames.index(g)] = 1.0
        for u in ul:
            X[i, 1 + len(gnames) + units.index(u)] = 1.0
    coef, _ = nnls(X, train.wall_sec.to_numpy())
    name = "M2 fitted + engine groups" if with_groups else "M1 fitted, no groups"
    return CostModel(name, tool, float(coef[0]) + _database_time(runs),
                     {g: float(coef[1 + k]) for k, g in enumerate(gnames)},
                     {u: float(coef[1 + len(gnames) + k]) for k, u in enumerate(units)},
                     {u: groups[u] for u in units})


def evaluate(model: CostModel, runs: pd.DataFrame, split="test") -> pd.DataFrame:
    """Per-run predicted vs measured time (CodeQL measured time includes the median database time)."""
    sel = runs[(runs.kind == "subset") & (runs.split == split)] if split else runs[runs.n_units > 0]
    db = _database_time(runs)
    out = []
    for r in sel.itertuples():
        real = r.wall_sec + db
        pred = model.predict(r.unit_list)
        out.append({"model": model.name, "tool": model.tool, "run_id": r.run_id, "kind": r.kind,
                    "n_units": r.n_units, "real_sec": real, "pred_sec": pred,
                    "rel_err": (pred - real) / real})
    return pd.DataFrame(out)


def fit_all(tool: str, units: list[str]):
    """Fit M0, M1, M2 for one tool; returns (models, test predictions table)."""
    runs = load_runs(tool)
    groups = engine_groups(tool, units, runs)
    models = [fit_m0(tool, runs, units, groups),
              fit_nnls(tool, runs, units, groups, with_groups=False),
              fit_nnls(tool, runs, units, groups, with_groups=True)]
    preds = pd.concat([evaluate(m, runs) for m in models], ignore_index=True)
    return models, preds
