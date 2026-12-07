"""Synthetic instances with the statistics of the real one (experiment E5 and unit tests).

Each synthetic rule copies a randomly chosen *template* rule of the real instance: its category, its TP
rate and FP rate inside that category, its own cost and its engine-group kind. Keeping the category
matters: in the real data FP-free rules exist only in some categories (crypto, hash, weakrand,
securecookie); moving them to injection categories would make perfect scores reachable. Coverage is correlated, as in the
real data: every case gets a latent "detectability" d_i ~ Beta(0.5, 0.5); a rule that must cover k cases
of a category samples them without replacement with probability ∝ d_i. So rules of one category
overlap heavily, and some cases are covered by almost nobody.

Tools: `rules_per_tool` rules each (the real instance has about 15). Each tool has one engine group per
group kind of its template rules; tool and group fixed costs are sampled from the real ones.
"""
from __future__ import annotations

import numpy as np

from .instance import Instance


def _template_stats(t: Instance):
    stats = []
    for r in range(t.n_rules):
        f = t.fires[r]
        if len(f) == 0:
            continue
        cats, counts = np.unique(t.case_cat[f], return_counts=True)
        c = cats[np.argmax(counts)]
        pos = (t.case_cat == c) & t.case_real
        neg = (t.case_cat == c) & ~t.case_real
        tp = np.isin(np.flatnonzero(pos), f).sum() / max(pos.sum(), 1)
        fp = np.isin(np.flatnonzero(neg), f).sum() / max(neg.sum(), 1)
        kind = t.groups[t.rule_group[r]].split(":")[-1]
        stats.append((int(c), tp, fp, float(t.rule_cost[r]), kind))
    return stats


def generate(template: Instance, n_rules: int, rules_per_tool: int = 15, n_cases: int | None = None,
             seed: int = 0) -> Instance:
    rng = np.random.default_rng(seed)
    stats = _template_stats(template)
    n_cat = len(template.categories)

    # cases: same category sizes / positive shares as the template, optionally rescaled
    scale = 1.0 if n_cases is None else n_cases / template.n_cases
    case_cat, case_real = [], []
    for c in range(n_cat):
        n_pos = max(1, round(scale * ((template.case_cat == c) & template.case_real).sum()))
        n_neg = max(1, round(scale * ((template.case_cat == c) & ~template.case_real).sum()))
        case_cat += [c] * (n_pos + n_neg)
        case_real += [True] * n_pos + [False] * n_neg
    case_cat, case_real = np.array(case_cat), np.array(case_real)
    detect = rng.beta(0.5, 0.5, size=len(case_cat)) + 1e-6

    n_tools = max(1, int(np.ceil(n_rules / rules_per_tool)))
    tools = [f"tool{t}" for t in range(n_tools)]
    tool_cost = rng.choice(template.tool_cost, size=n_tools)
    groups, group_tool, group_cost, gidx = [], [], [], {}

    rules, rule_tool, rule_group, rule_cost, fires = [], [], [], [], []
    for r in range(n_rules):
        c, tp, fp, cost, kind = stats[rng.integers(len(stats))]
        t = r // rules_per_tool
        key = (t, kind)
        if key not in gidx:
            gidx[key] = len(groups)
            groups.append(f"tool{t}:{kind}")
            group_tool.append(t)
            group_cost.append(float(rng.choice(template.group_cost)) if len(template.group_cost) else 0.0)
        chosen = []
        for real, rate in ((True, tp), (False, fp)):
            pool = np.flatnonzero((case_cat == c) & (case_real == real))
            k = int(rng.binomial(len(pool), rate))
            if k:
                p = detect[pool] / detect[pool].sum()
                chosen.append(rng.choice(pool, size=k, replace=False, p=p))
        f = np.sort(np.concatenate(chosen)) if chosen else np.array([], dtype=int)
        rules.append(f"rule{r}")
        rule_tool.append(t)
        rule_group.append(gidx[key])
        rule_cost.append(cost * rng.uniform(0.8, 1.2))
        fires.append(f.astype(int))

    return Instance(rules, rule_tool, rule_group, np.array(rule_cost), tools, np.array(tool_cost),
                    groups, group_tool, np.array(group_cost), np.arange(len(case_cat)), case_real,
                    case_cat, [f"cat{c}" for c in range(n_cat)], fires)


def random_small(n_rules: int, n_cases: int = 60, n_cat: int = 3, n_tools: int = 2, seed: int = 0,
                 n_requires: int = 0) -> Instance:
    """A tiny unstructured random instance for unit tests (no template needed)."""
    rng = np.random.default_rng(seed)
    case_cat = rng.integers(n_cat, size=n_cases)
    case_real = rng.random(n_cases) < 0.5
    # make sure every category has at least one positive and one negative
    for c in range(n_cat):
        case_cat[2 * c], case_real[2 * c] = c, True
        case_cat[2 * c + 1], case_real[2 * c + 1] = c, False
    rule_tool = [int(rng.integers(n_tools)) for _ in range(n_rules)]
    groups, group_tool, rule_group = [], [], []
    for r in range(n_rules):
        key = f"t{rule_tool[r]}:g{int(rng.integers(2))}"
        if key not in groups:
            groups.append(key)
            group_tool.append(rule_tool[r])
        rule_group.append(groups.index(key))
    fires = [np.flatnonzero(rng.random(n_cases) < rng.uniform(0.05, 0.4)) for _ in range(n_rules)]
    requires = [[] for _ in range(n_rules)]
    for _ in range(n_requires):  # r needs q, with q < r so there are no cycles
        r = int(rng.integers(1, n_rules))
        q = int(rng.integers(r))
        if q not in requires[r]:
            requires[r].append(q)
    return Instance([f"r{r}" for r in range(n_rules)], rule_tool, rule_group,
                    rng.uniform(1, 10, n_rules), [f"t{t}" for t in range(n_tools)],
                    rng.uniform(5, 30, n_tools), groups, group_tool, rng.uniform(0, 15, len(groups)),
                    np.arange(n_cases), case_real, case_cat, [f"c{c}" for c in range(n_cat)], fires,
                    requires)
