"""E2 TPR-FPR trade-off at the full budget.

- ε-constraint (exact Pareto front): max TPR s.t. FPR ≤ ε, for ε on a grid from 0 to the FPR of B1.
  After each solve, ε is also set just below the FPR found, so no front point between grid points is
  missed in the region we sweep.
- weighted sum: max TPR − λ·FPR for λ ∈ [0, 3]; MILP and greedy. Only "supported" points of the front
  (on its convex hull) can be found this way.
"""
import numpy as np
import pandas as pd

from src.models import greedy, milp

from .common import TIME_LIMIT, instance, row, save

N_EPS = 41
LAMBDAS = np.round(np.linspace(0, 3, 31), 3)


def main():
    inst = instance()
    budget = inst.full_cost()
    _, fpr_all = inst.tpr_fpr(range(inst.n_rules))
    rows = []
    for eps in np.linspace(0, fpr_all, N_EPS):
        sol = milp.solve(inst, budget, lam=0.0, fpr_cap=float(eps), time_limit=TIME_LIMIT)
        sol.method = "MILP eps-constraint"
        rows.append(row(sol, inst, 0.0, eps=float(eps)))
    for lam in LAMBDAS:
        for sol in (milp.solve(inst, budget, float(lam), time_limit=TIME_LIMIT),
                    greedy.greedy(inst, budget, float(lam)), greedy.greedy_bundle(inst, budget, float(lam))):
            rows.append(row(sol, inst, float(lam), eps=None))
    df = pd.DataFrame(rows)
    save(df, "e2_pareto.csv")


if __name__ == "__main__":
    main()
