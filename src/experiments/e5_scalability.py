"""E5 scalability on synthetic instances generated from the real one (src/models/synthetic.py).

|R| ∈ {50, 100, 200, 500, 1000, 2000}, 5 instances each, λ = 1, budget = 50 % of the full cost.
MILP from scratch and MILP warm-started with the best greedy solution (300 s limit each: objective,
dual bound, gap, nodes), LP bound, greedy variants and local search (time, gap to the best known bound).
Writes one row per (size, seed, method).

The MILP rows report the score only. The cold and greedy-start runs were made with an earlier version
that broke ties with a cost term of 1e-7 per second inside the objective (no second stage); the
local-search-start runs use tie_break=False. Both solve the same problem up to that term.

"MILP" (cold start) is HiGHS with no incumbent given, i.e. its default behaviour; the empty selection is
feasible but is not passed, so "no solution" means HiGHS found no incumbent within the time limit.
Local search and the MILP warm-started with the local-search solution were added later. Resumable:
finished (size, seed) pairs are skipped; for pairs that lack these rows only they are computed (the
other rows are kept).
"""
import pandas as pd

from src.models import greedy, milp
from src.models.local_search import local_search_best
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
    have = {(int(r["n_rules"]), int(r["seed"]), r["method"]) for r in rows}
    for n in SIZES:
        for seed in SEEDS:
            if (n, seed) in done:
                _add_later_methods(rows, have, template, n, seed)
                continue
            inst = generate(template, n_rules=n, seed=1000 * n + seed)
            budget = BUDGET_FRAC * inst.full_cost()
            heur = [greedy.greedy(inst, budget, 1.0), greedy.greedy_singleton(inst, budget, 1.0),
                    greedy.greedy_bundle(inst, budget, 1.0)]
            best = max(heur, key=lambda h: h.objective)
            sols = [milp.solve(inst, budget, 1.0, time_limit=TIME_LIMIT),
                    milp.solve(inst, budget, 1.0, time_limit=TIME_LIMIT, warm_start=best.selected),
                    milp.solve(inst, budget, 1.0, relax=True, time_limit=TIME_LIMIT)] + heur + \
                [local_search_best(inst, budget, 1.0)]
            sols.append(_ls_start(inst, budget, sols[-1]))
            # best upper bound we have: the smallest MILP dual bound or LP value
            ub = min(b for b in (sols[0].bound, sols[1].bound, sols[2].lp_value, sols[-1].bound)
                     if b is not None and b == b)
            for s in sols:
                rows.append(_row(n, seed, inst, s, ub))
            def fmt(m):  # gap is None when HiGHS found no feasible solution within the time limit
                return f"{m.objective:.4f} ({m.runtime_sec:.0f}s gap {m.gap if m.gap is None else round(m.gap, 3)})"
            print(f"n={n} seed={seed}: MILP {fmt(sols[0])} | MILP+start {fmt(sols[1])} | "
                  f"best greedy {best.objective:.4f}", flush=True)
            save(pd.DataFrame(rows), "e5_scalability.csv")


def _ls_start(inst, budget, ls):
    # E5 compares scores and solve times only: no tie-breaking stage (tie_break=False), as in the other rows
    s = milp.solve(inst, budget, 1.0, time_limit=TIME_LIMIT, warm_start=ls.selected, tie_break=False)
    s.method = LS_START
    return s


LS_START = "MILP (local-search start)"


def _add_later_methods(rows, have, template, n, seed):
    if (n, seed, "Local search") in have and (n, seed, LS_START) in have:
        return
    inst = generate(template, n_rules=n, seed=1000 * n + seed)
    budget = BUDGET_FRAC * inst.full_cost()
    old = [r for r in rows if (r["n_rules"], r["seed"]) == (n, seed)]
    ls = local_search_best(inst, budget, 1.0)
    if (n, seed, "Local search") not in have:
        rows.append(_row(n, seed, inst, ls, old[0]["upper_bound"]))
    if (n, seed, LS_START) not in have:
        s = _ls_start(inst, budget, ls)
        bounds = [r["bound"] for r in old if r["method"].startswith("MILP")] + [s.bound]
        ub = min([old[0]["upper_bound"]] + [b for b in bounds if b is not None and b == b])
        rows.append(_row(n, seed, inst, s, ub))
        for r in rows:  # a tighter bound from the new run updates the gaps of the old rows
            if (r["n_rules"], r["seed"]) == (n, seed):
                r["upper_bound"] = ub
                r["gap_to_bound"] = (ub - r["objective"]) / max(abs(ub), 1e-12)
    print(f"n={n} seed={seed}: local search {ls.objective:.4f} ({ls.runtime_sec:.1f}s) | "
          f"MILP from it {rows[-1]['objective']:.4f} ({rows[-1]['runtime_sec']:.0f}s)", flush=True)
    save(pd.DataFrame(rows), "e5_scalability.csv")


def _row(n, seed, inst, s, ub):
    return {"n_rules": n, "seed": seed, "n_tools": len(inst.tools), "method": s.method,
            "objective": s.objective, "runtime_sec": s.runtime_sec, "bound": s.bound,
            "lp_value": s.lp_value, "mip_gap": s.gap, "nodes": s.nodes, "status": s.status,
            "upper_bound": ub, "gap_to_bound": (ub - s.objective) / max(abs(ub), 1e-12)}


if __name__ == "__main__":
    main()
