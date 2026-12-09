"""E5 scalability on synthetic instances generated from the real one (src/models/synthetic.py).

|R| ∈ {50, 100, 200, 500, 1000, 2000}, 5 instances each, λ = 1, budget = 50 % of the full cost.
MILP from scratch and MILP warm-started with the best greedy solution (300 s limit each: objective,
dual bound, gap, nodes), LP bound and greedy variants (time, gap to
the best known bound). Writes one row per (size, seed, method).
"""
import pandas as pd

from src.models import greedy, milp
from src.models.synthetic import generate

from .common import TIME_LIMIT, instance, save

SIZES = [50, 100, 200, 500, 1000, 2000]  # at 5000 even the LP relaxation exceeds 300 s (222k rows)
SEEDS = range(5)
BUDGET_FRAC = 0.5


def main():
    template = instance()
    rows = []
    for n in SIZES:
        for seed in SEEDS:
            inst = generate(template, n_rules=n, seed=1000 * n + seed)
            budget = BUDGET_FRAC * inst.full_cost()
            heur = [greedy.greedy(inst, budget, 1.0), greedy.greedy_singleton(inst, budget, 1.0),
                    greedy.greedy_bundle(inst, budget, 1.0)]
            best = max(heur, key=lambda h: h.objective)
            sols = [milp.solve(inst, budget, 1.0, time_limit=TIME_LIMIT),
                    milp.solve(inst, budget, 1.0, time_limit=TIME_LIMIT, warm_start=best.selected),
                    milp.solve(inst, budget, 1.0, relax=True, time_limit=TIME_LIMIT)] + heur
            # best upper bound we have: the smallest MILP dual bound or LP value
            ub = min(b for b in (sols[0].bound, sols[1].bound, sols[2].lp_value) if b is not None and b == b)
            for s in sols:
                rows.append({"n_rules": n, "seed": seed, "n_tools": len(inst.tools), "method": s.method,
                             "objective": s.objective, "runtime_sec": s.runtime_sec, "bound": s.bound,
                             "lp_value": s.lp_value, "mip_gap": s.gap, "nodes": s.nodes, "status": s.status,
                             "upper_bound": ub, "gap_to_bound": (ub - s.objective) / max(abs(ub), 1e-12)})
            print(f"n={n} seed={seed}: MILP {sols[0].objective:.4f} ({sols[0].runtime_sec:.0f}s gap {sols[0].gap:.3f}) | "
                  f"MILP+start {sols[1].objective:.4f} ({sols[1].runtime_sec:.0f}s gap {sols[1].gap:.3f}) | "
                  f"best greedy {best.objective:.4f}", flush=True)
            save(pd.DataFrame(rows), "e5_scalability.csv")


if __name__ == "__main__":
    main()
