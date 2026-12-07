"""Build data/processed/instance.json from the raw measurements (PROJECT_SPEC §3).

  fires(u)   = test cases on which unit u's *solo run* reports a matching finding (official matching)
  costs      = cost model with the lowest test error per tool (M0/M1/M2, src/data/cost_model.py)
  pruning    = candidates whose solo run matches no test case are dropped

Also writes data/processed/units.csv (one row per unit), data/processed/cost_models.csv (test error of
each model) and data/processed/cost_predictions.csv, and checks detection additivity: the findings of
every measured configuration should equal the union of its units' solo findings.

Usage (inside the container):  python -m src.data.build_instance
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .candidates import EXPECTED, candidate_units, match_findings
from .cost_model import COSTS, fit_all, load_runs
from .parsers import load_expected

TOOLS = ["semgrep", "spotbugs", "codeql"]
OUT = Path("data/processed")


def _findings(tool):
    f = pd.read_csv(COSTS / f"{tool}_findings.csv.gz")
    f["tool"] = tool
    if "pattern" in f.columns:  # SpotBugs reports patterns; keep them as the reported "rule"
        f = f.rename(columns={"pattern": "reported"})
    else:
        f = f.rename(columns={"unit": "reported"})
    return f


def solo_fires(tool, runs, findings, expected):
    """unit -> sorted list of matched test ids, from the first solo run of each unit."""
    solo = runs[(runs.kind == "solo")].sort_values("rep").drop_duplicates("units")
    fires = {}
    for r in solo.itertuples():
        f = findings[findings.run_id == r.run_id]
        m = match_findings(f, expected) if len(f) else f
        fires[r.units] = sorted(set(int(t) for t in m["test_id"])) if len(m) else []
    return fires


def additivity_check(tool, runs, findings):
    """For every multi-unit run: reported (rule, test_id) pairs vs the union of its units' solo pairs."""
    pairs = findings.groupby("run_id").apply(lambda d: set(zip(d.reported, d.test_id)), include_groups=False)
    solo = runs[runs.kind == "solo"].sort_values("rep").drop_duplicates("units")
    solo_pairs = {r.units: pairs.get(r.run_id, set()) for r in solo.itertuples()}
    rows = []
    for r in runs[runs.kind.isin(["subset", "full"])].itertuples():
        got = pairs.get(r.run_id, set())
        union = set().union(*(solo_pairs[u] for u in r.unit_list))
        rows.append({"tool": tool, "run_id": r.run_id, "n_units": r.n_units,
                     "only_in_config": len(got - union), "only_in_solos": len(union - got),
                     "union_size": len(union)})
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    expected = load_expected(EXPECTED)
    instance = {"tools": {}, "groups": {}, "rules": {}, "fires": {}}
    unit_rows, model_rows, pred_rows, add_rows = [], [], [], []

    for tool in TOOLS:
        units = candidate_units(tool)
        runs = load_runs(tool)
        findings = _findings(tool)
        fires = solo_fires(tool, runs, findings, expected)
        add_rows.append(additivity_check(tool, runs, findings))

        models, preds = fit_all(tool, units)
        pred_rows.append(preds)
        err = preds.assign(abs_err=preds.rel_err.abs()).groupby("model").abs_err.agg(["mean", "max"])
        for m in models:
            model_rows.append({"tool": tool, "model": m.name, "mape": err.loc[m.name, "mean"],
                               "max_ape": err.loc[m.name, "max"], "fixed": m.fixed,
                               "groups": json.dumps({g: round(v, 3) for g, v in m.group_cost.items()})})
        best = min(models, key=lambda m: err.loc[m.name, "mean"])
        print(f"[{tool}] cost model: {best.name} (test MAPE {err.loc[best.name, 'mean']:.1%})")

        kept = [u for u in units if fires.get(u)]
        print(f"[{tool}] {len(units)} candidates, {len(kept)} kept after solo-run matching")
        instance["tools"][tool] = {"fixed_cost_sec": best.fixed, "cost_model": best.name}
        for g in sorted({best.unit_group[u] for u in kept}):
            instance["groups"][g] = {"tool": tool, "cost_sec": best.group_cost.get(g, 0.0)}
        for u in kept:
            instance["rules"][u] = {"tool": tool, "group": best.unit_group[u], "cost_sec": best.unit_cost[u]}
            instance["fires"][u] = fires[u]
        exp_idx = expected.set_index("test_id")
        for u in units:
            ids = fires.get(u, [])
            real = exp_idx.loc[ids, "real"] if ids else pd.Series(dtype=bool)
            unit_rows.append({"tool": tool, "unit": u, "group": best.unit_group[u], "kept": u in kept,
                              "cost_sec": best.unit_cost[u], "tp": int(real.sum()), "fp": int((~real).sum()),
                              "categories": ",".join(sorted(set(exp_idx.loc[ids, "category"]))) if ids else ""})

    instance["cases"] = [{"id": int(r.test_id), "category": r.category, "real": bool(r.real)}
                         for r in expected.itertuples()]
    instance["meta"] = {
        "benchmark": "OWASP Benchmark for Java 1.2",
        "n_cases": len(expected), "n_positive": int(expected.real.sum()),
        "n_rules": len(instance["rules"]), "n_groups": len(instance["groups"]),
        "n_tools": len(instance["tools"]),
        "note": "costs in seconds of single-threaded wall time; see PROJECT_SPEC §3.1",
    }
    (OUT / "instance.json").write_text(json.dumps(instance, indent=1))
    pd.DataFrame(unit_rows).to_csv(OUT / "units.csv", index=False)
    pd.DataFrame(model_rows).to_csv(OUT / "cost_models.csv", index=False)
    pd.concat(pred_rows, ignore_index=True).to_csv(OUT / "cost_predictions.csv", index=False)
    add = pd.concat(add_rows, ignore_index=True)
    add.to_csv(OUT / "additivity_check.csv", index=False)
    print(f"instance: {instance['meta']}")
    print("detection additivity: runs with differences:",
          int(((add.only_in_config > 0) | (add.only_in_solos > 0)).sum()), "of", len(add))


if __name__ == "__main__":
    main()
