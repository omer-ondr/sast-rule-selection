"""E4 generalization: select on a stratified half of the test cases, evaluate on the other half.

10 seeds. The cost model does not depend on the split. Baselines B1-B3 need no training; they are
evaluated on the same test halves so all methods are compared on identical data.
"""
import pandas as pd

from src.models.baselines import b1_all, b2_each_tool, b3_union_defaults

from .common import instance, optimizers, row, save, stratified_split

SEEDS = range(10)
FRACTIONS = [1.0, 0.5]


def main():
    inst = instance()
    full = inst.full_cost()
    rows = []
    for seed in SEEDS:
        mask = stratified_split(inst, seed)
        train, test = inst.restrict_cases(mask), inst.restrict_cases(~mask)
        for frac in FRACTIONS:
            for sol in optimizers(train, frac * full, 1.0, with_lp=False):
                r_train = row(sol, train, 1.0)
                r_test = row(sol, test, 1.0)
                rows.append({**r_test, "seed": seed, "budget_frac": frac,
                             "train_score": r_train["score"], "test_score": r_test["score"]})
        for sol in [b1_all(test), *b2_each_tool(test), b3_union_defaults(test)]:
            r = row(sol, test, 1.0)
            rows.append({**r, "seed": seed, "budget_frac": None, "train_score": None, "test_score": r["score"]})
    df = pd.DataFrame(rows)
    save(df, "e4_generalization.csv")
    summ = df.groupby(["budget_frac", "method"], dropna=False)[["train_score", "test_score"]].agg(["mean", "std"])
    print(summ.round(3).to_string())


if __name__ == "__main__":
    main()
