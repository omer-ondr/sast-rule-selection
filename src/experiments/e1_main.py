"""E1 main result: λ = 1, budget = cost of B1 (all rules) and 75/50/25 % of it.

Rows: MILP, LP relaxation (upper bound), greedy variants, B4 for every budget; B1-B3 once
(they do not depend on the budget; `within_budget` says whether they would fit).
"""
import pandas as pd

from src.models.baselines import b1_all, b2_each_tool, b3_union_defaults

from .common import instance, optimizers, row, save

FRACTIONS = [1.0, 0.75, 0.5, 0.25]


def main():
    inst = instance()
    full = inst.full_cost()
    rows = []
    for frac in FRACTIONS:
        budget = frac * full
        for sol in optimizers(inst, budget, 1.0):
            rows.append(row(sol, inst, 1.0, budget_frac=frac, budget_sec=budget))
    for sol in [b1_all(inst), *b2_each_tool(inst), b3_union_defaults(inst)]:
        rows.append(row(sol, inst, 1.0, budget_frac=None, budget_sec=None))
    df = pd.DataFrame(rows)
    save(df, "e1_main.csv")
    print(df[["budget_frac", "method", "score", "tpr", "fpr", "cost_sec", "n_rules", "tools",
              "runtime_sec"]].to_string(index=False, float_format=lambda v: f"{v:.3f}"))


if __name__ == "__main__":
    main()
