"""E5 scalability on synthetic instances generated from the real one (src/models/synthetic.py).

|R| ∈ {50, 100, 200, 500, 1000, 2000}, 5 instances each, λ = 1, budget = 50 % of the full cost.
MILP from scratch and MILP warm-started with the best greedy solution (300 s limit each: objective,
dual bound, gap, nodes), LP bound and greedy variants (time, gap to
the best known bound). Writes one row per (size, seed, method).
"""
import pandas as pd

from src.models import greedy, milp
from src.models.synthetic import generate

from .common import RESULTS, TIME_LIMIT, instance, save

SIZES = [50, 100, 200, 500, 1000, 2000]  # at 5000 even the LP relaxation exceeds 300 s (222k rows)
SEEDS = range(5)
BUDGET_FRAC = 0.5


def main():
    template = instance()
    out = RESULTS / "e5_scalability.csv"
    rows = pd.read_csv(out).to_dict("records") if out.exists() else []  # resume: skip finished instances
    done = {(int(r["n_rules"]), int(r["seed"])) for r in rows}
    for n in SIZES:
        for seed in SEEDS:
            if (n, seed) in done:
                continue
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
            def fmt(m):  # gap is None when HiGHS found no feasible solution within the time limit
                return f"{m.objective:.4f} ({m.runtime_sec:.0f}s gap {m.gap if m.gap is None else round(m.gap, 3)})"
            print(f"n={n} seed={seed}: MILP {fmt(sols[0])} | MILP+start {fmt(sols[1])} | "
                  f"best greedy {best.objective:.4f}", flush=True)
            save(pd.DataFrame(rows), "e5_scalability.csv")


if __name__ == "__main__":
    main()
