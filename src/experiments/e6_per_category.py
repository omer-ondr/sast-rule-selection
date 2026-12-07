"""E6 per-category breakdown: TPR/FPR per CWE category and the tools chosen for it (λ = 1)."""
import numpy as np
import pandas as pd

from src.models import milp
from src.models.baselines import b1_all, b2_each_tool

from .common import TIME_LIMIT, instance, save


def per_category(inst, sel, label):
    cov = inst.covered(sel)
    rows = []
    for c, name in enumerate(inst.categories):
        pos = (inst.case_cat == c) & inst.case_real
        neg = (inst.case_cat == c) & ~inst.case_real
        rules = [r for r in sel if np.any(inst.case_cat[inst.fires[r]] == c)]
        rows.append({"config": label, "category": name, "tpr": cov[pos].mean(), "fpr": cov[neg].mean(),
                     "n_rules": len(rules),
                     "rules": ";".join(f"{inst.tools[inst.rule_tool[r]]}:{inst.rules[r]}" for r in rules)})
    return rows


def main():
    inst = instance()
    full = inst.full_cost()
    rows = []
    for frac in (1.0, 0.5, 0.25):
        sol = milp.solve(inst, frac * full, 1.0, time_limit=TIME_LIMIT)
        rows += per_category(inst, sol.selected, f"MILP {int(frac * 100)}% budget")
    rows += per_category(inst, b1_all(inst).selected, "B1 all rules")
    for b in b2_each_tool(inst):
        rows += per_category(inst, b.selected, b.method)
    save(pd.DataFrame(rows), "e6_per_category.csv")


if __name__ == "__main__":
    main()
