"""E2 TPR-FPR trade-off at the full budget.

- ε-constraint (exact Pareto front): max TPR s.t. FPR ≤ ε, ties broken by the smallest FPR. Start with
  ε = FPR of all rules; after each solve set ε just below the FPR found (by STEP), until ε < 0. Every
  solution is Pareto-optimal, and no Pareto point with an FPR gap larger than STEP to its neighbour is
  skipped. STEP is below the smallest difference of two case weights (3.6e-6). The ε-row is scaled
  (milp.FPR_ROW_SCALE): unscaled, HiGHS's row tolerance of 1e-6 let it return the previous point again
  and the loop never ended.
- weighted sum: max TPR − λ·FPR for λ ∈ [0, 3]; MILP and greedy. Only "supported" points of the front
  (on its convex hull) can be found this way.
"""
import numpy as np
import pandas as pd

from src.models import greedy, milp

from .common import TIME_LIMIT, instance, row, save

STEP = 1e-6
LAMBDAS = np.round(np.linspace(0, 3, 31), 3)


def main():
    inst = instance()
    budget = inst.full_cost()
    _, fpr_all = inst.tpr_fpr(range(inst.n_rules))
    rows = []
    eps, prev = fpr_all + STEP, np.inf
    while eps >= 0:
        sol = milp.solve(inst, budget, lam=0.0, fpr_cap=float(eps), time_limit=TIME_LIMIT)
        assert sol.status == "Optimal", sol.status
        fpr = inst.tpr_fpr(sol.selected)[1]
        assert fpr < prev, (fpr, prev)  # the loop makes progress
        prev = fpr
        sol.method = "MILP eps-constraint"
        rows.append(row(sol, inst, 0.0, eps=float(eps)))
        eps = fpr - STEP
    for lam in LAMBDAS:
        for sol in (milp.solve(inst, budget, float(lam), time_limit=TIME_LIMIT),
                    greedy.greedy(inst, budget, float(lam)), greedy.greedy_bundle(inst, budget, float(lam))):
            rows.append(row(sol, inst, float(lam), eps=None))
    df = pd.DataFrame(rows)
    save(df, "e2_pareto.csv")


if __name__ == "__main__":
    main()
