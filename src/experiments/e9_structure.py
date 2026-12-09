"""E9 why the real instance is easy: structure checks behind Section VI-B.

1. Category span: how many rules report cases of more than one category.
2. Exact optimum without the MILP: with the full budget the budget does not bind (checked: the cost of the
   chosen set is below B), and the objective separates by category except for the few rules that span
   categories. For every tool subset and every on/off choice of the spanning rules we take the best rule
   subset per category by enumeration. The best over all of them is the unconstrained optimum.
3. Local search from the empty set and from the greedy solution, separately, at the E1 budgets.

Writes results/e9_structure.csv (one row per check, columns: check, key, value).
"""
import itertools

import pandas as pd

from src.models import greedy
from src.models.local_search import local_search

from .common import instance, save


def category_enumeration(inst):
    cats = range(len(inst.categories))
    span = [r for r in range(inst.n_rules) if len(set(inst.case_cat[inst.fires[r]])) > 1]
    by_cat = {c: [r for r in range(inst.n_rules) if r not in span and len(inst.fires[r])
                  and set(inst.case_cat[inst.fires[r]]) == {c}] for c in cats}
    best = {}
    for k in range(1, len(inst.tools) + 1):
        for tools in itertools.combinations(range(len(inst.tools)), k):
            top = (-1.0, None)
            for on in itertools.product([0, 1], repeat=len(span)):
                fixed = [r for r, o in zip(span, on) if o and inst.rule_tool[r] in tools]
                sel = []
                for c in cats:
                    cand = [r for r in by_cat[c] if inst.rule_tool[r] in tools]
                    mask = inst.case_cat == c
                    best_c = (-2.0, [])
                    for m in range(len(cand) + 1):
                        for sub in itertools.combinations(cand, m):
                            s = set(fixed) | {q for r in sub for q in inst.closure(r)}
                            cov = inst.covered(s) & mask
                            v = inst.weight[cov & inst.case_real].sum() - inst.weight[cov & ~inst.case_real].sum()
                            if v > best_c[0] + 1e-12:
                                best_c = (v, list(sub))
                    sel += best_c[1]
                s = sorted(set(fixed) | {q for r in sel for q in inst.closure(r)})
                v = inst.objective(s)
                if v > top[0] + 1e-12:
                    top = (v, s)
            best["+".join(inst.tools[t] for t in tools)] = top
    return span, by_cat, best


def main():
    inst = instance()
    full = inst.full_cost()
    rows = []
    span, by_cat, best = category_enumeration(inst)
    rows += [("span", "n_rules", inst.n_rules), ("span", "n_multi_category", len(span)),
             ("span", "multi_category_rules", ";".join(inst.rules[r] for r in span)),
             ("span", "max_rules_per_category", max(len(v) for v in by_cat.values()))]
    for tools, (v, s) in best.items():
        rows += [("enumeration", f"score {tools}", v), ("enumeration", f"cost {tools}", inst.cost(s))]
    v, s = max(best.values(), key=lambda t: t[0])
    rows += [("enumeration", "best_score", v), ("enumeration", "best_cost", inst.cost(s)),
             ("enumeration", "full_budget", full)]
    for frac in [1.0, 0.75, 0.5, 0.25, 0.1]:
        b = frac * full
        g = greedy.greedy(inst, b)
        rows += [("local_search", f"empty {frac}", local_search(inst, b).objective),
                 ("local_search", f"greedy {frac}", local_search(inst, b, start=g.selected).objective),
                 ("local_search", f"greedy_only {frac}", g.objective)]
    df = pd.DataFrame(rows, columns=["check", "key", "value"])
    save(df, "e9_structure.csv")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
