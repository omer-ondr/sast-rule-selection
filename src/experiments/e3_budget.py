"""E3 objective vs budget (λ = 1): MILP, LP bound, greedy variants, B4, budgets 5 % ... 100 %."""
import numpy as np
import pandas as pd

from .common import instance, optimizers, row, save


def main():
    inst = instance()
    full = inst.full_cost()
    rows = []
    for frac in np.round(np.arange(0.05, 1.0001, 0.05), 2):
        for sol in optimizers(inst, frac * full, 1.0):
            rows.append(row(sol, inst, 1.0, budget_frac=float(frac), budget_sec=frac * full))
    save(pd.DataFrame(rows), "e3_budget.csv")


if __name__ == "__main__":
    main()
