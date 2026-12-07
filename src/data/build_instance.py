"""Build data/processed/instance.json from the raw measurements (PROJECT_SPEC §3).

Detection model
  - attribution: reported rule id -> decision unit. Semgrep/CodeQL: the rule/query itself. SpotBugs:
    the detector whose *solo run* reports that bug pattern (plugin metadata only as a fallback for a
    pattern never reported in a solo run).
  - fires(u): matched test cases (official scorecard matching) that the **full** configuration run
    attributes to u. Detectors can change each other's output (measured: phase 2), so the behaviour
    inside a configuration is a better model of practice than a unit running alone.
  - requires(u): prerequisites found in the data: u reports only when another unit q is also enabled
    (SpotBugs TDesUsageDetector needs PotentialValueTracker). The MILP gets x_u ≤ x_q.
  - check: for every measured multi-unit configuration S, the score predicted by this model (union of
    fires(u), u ∈ S with prerequisites met) is compared with the score of the findings that run
    really produced; the naive "union of solo runs" model is reported too.
Costs: the cost model with the lowest held-out error per tool (M0/M1/M2, src/data/cost_model.py).
Pruning: candidates that fire on no test case and are no one's prerequisite are dropped.

Outputs (data/processed/): instance.json, units.csv, cost_models.csv, cost_predictions.csv,
detection_check.csv.     Usage (inside the container):  python -m src.data.build_instance
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .candidates import EXPECTED, candidate_units, match_findings
from .cost_model import COSTS, fit_all, load_runs
from .parsers import load_expected, spotbugs_detector_map

TOOLS = ["semgrep", "spotbugs", "codeql"]
OUT = Path("data/processed")
MIN_RUNS = 3  # a prerequisite needs >= 3 measured runs with it and >= 3 without it


def _findings(tool):
    f = pd.read_csv(COSTS / f"{tool}_findings.csv.gz")
    f["tool"] = tool
    if "pattern" in f.columns:  # SpotBugs reports patterns; keep them as the reported "rule"
        f = f.rename(columns={"pattern": "reported"})
    else:
        f = f.rename(columns={"unit": "reported"})
    return f


def _first(runs, kind):
    return runs[runs.kind == kind].sort_values("rep")


def attribution(tool, units, runs, findings) -> dict[str, list[str]]:
    """reported rule id -> units that can report it (usually exactly one)."""
    if tool != "spotbugs":
        return {u: [u] for u in units}
    attr: dict[str, list[str]] = {}
    for r in _first(runs, "solo").drop_duplicates("units").itertuples():
        for pat in findings.loc[findings.run_id == r.run_id, "reported"].unique():
            attr.setdefault(pat, []).append(r.units)
    dm = spotbugs_detector_map()
    for pat, det in zip(dm.pattern, dm.detector):  # fallback: patterns never seen in a solo run
        if pat not in attr and det in units:
            attr[pat] = [det]
    return attr


def matched_pairs(run_findings, attr, solo_raw, expected) -> set[tuple[str, int]]:
    """(unit, test_id) pairs of a run's findings that the official scorecard matches.

    A pattern reported by several detectors (SpotBugs TRUST_BOUNDARY_VIOLATION) is attributed per test
    case to the detectors whose solo run reported that (pattern, test); to all of them if none did."""
    if run_findings.empty:
        return set()
    m = match_findings(run_findings.assign(unit=run_findings.reported), expected)
    out = set()
    for p, t in zip(m.reported, m.test_id):
        us = attr.get(p, [])
        if len(us) > 1:
            us = [u for u in us if (p, int(t)) in solo_raw.get(u, set())] or us
        out |= {(u, int(t)) for u in us}
    return out


def find_prerequisites(units, runs, run_pairs) -> dict[str, list[str]]:
    """u requires q if, over all multi-unit runs containing u, u reports something iff q is enabled."""
    multi = runs[runs.kind.isin(["subset", "full"])]
    req = {}
    for u in units:
        rs = [(set(r.unit_list), any(p[0] == u for p in run_pairs[r.run_id]))
              for r in multi.itertuples() if u in r.unit_list]
        found = [f for _, f in rs]
        if not rs or all(found) or not any(found):
            continue
        for q in units:
            n_with = sum(q in s for s, _ in rs)
            if q == u or n_with < MIN_RUNS or len(rs) - n_with < MIN_RUNS:
                continue  # too few runs with and without q to tell
            if all(f == (q in s) for s, f in rs):
                req.setdefault(u, []).append(q)
    return req


def official_score(test_ids, expected) -> float:
    hit = expected.test_id.isin(test_ids)
    s = []
    for _, g in expected.assign(hit=hit).groupby("category"):
        s.append(g[g.real].hit.mean() - g[~g.real].hit.mean())
    return float(sum(s) / len(s))


def detection_check(tool, runs, run_pairs, fires, solo_pairs, requires, expected):
    rows = []
    for r in runs[runs.kind.isin(["subset", "full"])].itertuples():
        actual = {t for _, t in run_pairs[r.run_id]}
        S = set(r.unit_list)
        model = {t for u in S if set(requires.get(u, [])) <= S for t in fires.get(u, [])}
        solo = {t for u in S for _, t in solo_pairs.get(u, set())}
        s_act = official_score(actual, expected)
        rows.append({"tool": tool, "run_id": r.run_id, "kind": r.kind, "n_units": r.n_units,
                     "cases_actual": len(actual),
                     "model_only": len(model - actual), "actual_only_model": len(actual - model),
                     "solo_only": len(solo - actual), "actual_only_solo": len(actual - solo),
                     "score_actual": s_act,
                     "score_err_model": official_score(model, expected) - s_act,
                     "score_err_solo_union": official_score(solo, expected) - s_act})
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    expected = load_expected(EXPECTED)
    instance = {"tools": {}, "groups": {}, "rules": {}, "fires": {}, "requires": {}}
    unit_rows, model_rows, pred_rows, check_rows = [], [], [], []
    exp_idx = expected.set_index("test_id")

    for tool in TOOLS:
        units = candidate_units(tool)
        runs = load_runs(tool)
        findings = _findings(tool)
        attr = attribution(tool, units, runs, findings)
        solo_raw = {r.units: set(zip(findings.reported[findings.run_id == r.run_id],
                                     findings.test_id[findings.run_id == r.run_id].astype(int)))
                    for r in _first(runs, "solo").drop_duplicates("units").itertuples()}
        shared = {p: us for p, us in attr.items() if len(us) > 1}
        if shared:
            print(f"[{tool}] patterns reported by several units: {shared}")
        run_pairs = {rid: matched_pairs(g, attr, solo_raw, expected) for rid, g in findings.groupby("run_id")}
        for rid in runs.run_id:
            run_pairs.setdefault(rid, set())

        full_run = _first(runs, "full").run_id.iloc[0]
        fires = {u: sorted({t for v, t in run_pairs[full_run] if v == u}) for u in units}
        solo_pairs = {r.units: run_pairs[r.run_id] for r in _first(runs, "solo").drop_duplicates("units").itertuples()}
        requires = find_prerequisites(units, runs, run_pairs)
        if requires:
            print(f"[{tool}] prerequisites found: {requires}")
        check_rows.append(detection_check(tool, runs, run_pairs, fires, solo_pairs, requires, expected))

        models, preds = fit_all(tool, units)
        pred_rows.append(preds)
        err = preds.assign(abs_err=preds.rel_err.abs()).groupby("model").abs_err.agg(["mean", "max"])
        for m in models:
            model_rows.append({"tool": tool, "model": m.name, "mape": err.loc[m.name, "mean"],
                               "max_ape": err.loc[m.name, "max"], "fixed": m.fixed,
                               "groups": json.dumps({g: round(v, 3) for g, v in m.group_cost.items()})})
        best = min(models, key=lambda m: err.loc[m.name, "mean"])
        print(f"[{tool}] cost model: {best.name} (held-out MAPE {err.loc[best.name, 'mean']:.1%})")

        kept = [u for u in units if fires[u]]
        kept += [q for u in kept for q in requires.get(u, []) if q not in kept]
        print(f"[{tool}] {len(units)} candidates, {len(kept)} kept")
        instance["tools"][tool] = {"fixed_cost_sec": best.fixed, "cost_model": best.name}
        for g in sorted({best.unit_group[u] for u in kept}):
            instance["groups"][g] = {"tool": tool, "cost_sec": best.group_cost.get(g, 0.0)}
        for u in kept:
            instance["rules"][u] = {"tool": tool, "group": best.unit_group[u], "cost_sec": best.unit_cost[u]}
            instance["fires"][u] = fires[u]
            if requires.get(u):
                instance["requires"][u] = requires[u]
        for u in units:
            ids = fires[u]
            real = exp_idx.loc[ids, "real"] if ids else pd.Series(dtype=bool)
            unit_rows.append({"tool": tool, "unit": u, "group": best.unit_group[u], "kept": u in kept,
                              "requires": ";".join(requires.get(u, [])), "cost_sec": best.unit_cost[u],
                              "tp": int(real.sum()), "fp": int((~real).sum()),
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
    chk = pd.concat(check_rows, ignore_index=True)
    chk.to_csv(OUT / "detection_check.csv", index=False)
    print(f"instance: {instance['meta']}")
    print(chk.groupby("tool")[["score_err_model", "score_err_solo_union"]].agg(lambda s: s.abs().max()).round(4)
          .rename(columns=lambda c: "max|" + c + "|").to_string())


if __name__ == "__main__":
    main()
