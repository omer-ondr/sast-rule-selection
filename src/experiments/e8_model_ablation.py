"""E8 why measure: optimize with the naive models, evaluate with the validated ones.

Two naive instances differ from the real one in a single modelling assumption each:
  (a) additive cost: scan time = sum of the rules' solo-run times (cost model M0, no fixed charges shared);
  (b) additive detection: a rule reports in any configuration what it reports alone (SpotBugs solo runs, no
      prerequisite). Semgrep and CodeQL are identical in both models (verified in E7c).
For every budget the MILP is solved on the naive instance; its selection is then scored and costed with the
validated models (the real instance). Writes results/e8_model_ablation.csv.
"""
import numpy as np
import pandas as pd

from src.data.build_instance import _findings, _first, attribution, matched_pairs
from src.data.candidates import EXPECTED, candidate_units
from src.data.cost_model import fit_all, load_runs
from src.data.parsers import load_expected
from src.models import milp
from src.models.instance import Instance

from .common import TIME_LIMIT, instance, save

FRACS = np.round(np.arange(0.05, 1.0001, 0.05), 2)


def naive_cost(inst: Instance) -> Instance:
    tool_cost, rule_cost = inst.tool_cost.copy(), inst.rule_cost.copy()
    for t, tool in enumerate(inst.tools):
        m0 = fit_all(tool, candidate_units(tool))[0][0]
        assert m0.name.startswith("M0")
        tool_cost[t] = m0.fixed
        for r, name in enumerate(inst.rules):
            if inst.rule_tool[r] == t:
                rule_cost[r] = m0.unit_cost[name]
    return Instance(inst.rules, inst.rule_tool, inst.rule_group, rule_cost, inst.tools, tool_cost, inst.groups,
                    inst.group_tool, np.zeros(len(inst.groups)), inst.case_ids, inst.case_real, inst.case_cat,
                    inst.categories, inst.fires, [list(q) for q in inst.requires])


def naive_detection(inst: Instance) -> Instance:
    tool = "spotbugs"
    expected = load_expected(EXPECTED)
    units = candidate_units(tool)
    runs, findings = load_runs(tool), _findings(tool)
    attr = attribution(tool, units, runs, findings)
    solo_raw = {r.units: set(zip(findings.reported[findings.run_id == r.run_id],
                                 findings.test_id[findings.run_id == r.run_id].astype(int)))
                for r in _first(runs, "solo").drop_duplicates("units").itertuples()}
    pos = {int(c): k for k, c in enumerate(inst.case_ids)}
    fires = list(inst.fires)
    for r in _first(runs, "solo").drop_duplicates("units").itertuples():
        if r.units not in inst.rules:
            continue
        pairs = matched_pairs(findings[findings.run_id == r.run_id], attr, solo_raw, expected)
        fires[inst.rules.index(r.units)] = np.array(sorted(pos[t] for u, t in pairs if u == r.units), dtype=int)
    return Instance(inst.rules, inst.rule_tool, inst.rule_group, inst.rule_cost, inst.tools, inst.tool_cost,
                    inst.groups, inst.group_tool, inst.group_cost, inst.case_ids, inst.case_real, inst.case_cat,
                    inst.categories, fires, None)


def main():
    real = instance()
    full = real.full_cost()
    variants = {"validated models": real, "additive cost (M0)": naive_cost(real),
                "additive detection": naive_detection(real)}
    rows = []
    for frac in FRACS:
        B = frac * full
        for name, inst in variants.items():
            sol = milp.solve(inst, B, 1.0, time_limit=TIME_LIMIT)
            S = sol.selected
            rows.append({"budget_frac": frac, "budget_sec": B, "model": name,
                         "believed_score": inst.objective(S, 1.0), "believed_cost": inst.cost(S),
                         "true_score": real.objective(S, 1.0), "true_cost": real.cost(S),
                         "over_budget": real.cost(S) > B + 1e-6, "n_rules": len(S),
                         "tools": "+".join(sorted({real.tools[real.rule_tool[r]] for r in S})),
                         "selected": ";".join(real.rules[r] for r in S)})
    df = pd.DataFrame(rows)
    save(df, "e8_model_ablation.csv")
    piv = df.pivot_table(index="budget_frac", columns="model", values="true_score")
    print(piv.round(3).to_string())
    print(df[df.model != "validated models"].groupby("model")[["believed_score", "true_score"]].mean().round(3))


if __name__ == "__main__":
    main()
