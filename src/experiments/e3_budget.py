"""E3 objective vs budget (λ = 1): MILP, LP bound, greedy variants, local search, B4, budgets 5 % ... 100 %.

Tie-break check: every budget is also solved without the MILP's second (cheapest-set) stage (tie_break=False);
the column score_no_tiebreak must equal the MILP score (asserted).
"""
import numpy as np
import pandas as pd

from src.models import milp

from .common import TIME_LIMIT, instance, optimizers, row, save


def main():
    inst = instance()
    full = inst.full_cost()
    rows = []
    for frac in np.round(np.arange(0.05, 1.0001, 0.05), 2):
        plain = milp.solve(inst, frac * full, 1.0, time_limit=TIME_LIMIT, tie_break=False)
        for sol in optimizers(inst, frac * full, 1.0):
            r = row(sol, inst, 1.0, budget_frac=float(frac), budget_sec=frac * full)
            if sol.method == "MILP":
                r["score_no_tiebreak"] = plain.objective
                assert abs(plain.objective - sol.objective) < 1e-9, (frac, plain.objective, sol.objective)
            rows.append(r)
    save(pd.DataFrame(rows), "e3_budget.csv")


if __name__ == "__main__":
    main()
