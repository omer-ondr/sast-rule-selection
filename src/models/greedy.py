"""Cost-benefit greedy heuristics (PROJECT_SPEC §5).

`greedy`          : repeatedly add the rule with the largest marginal gain per marginal cost (the cost
                    includes a_t and b_g if the rule's tool/engine is not yet running) among the rules
                    that still fit the budget; stop when no rule has positive gain.
`greedy_singleton`: the better of `greedy` and the best single feasible rule. For λ = 0 and no fixed
                    charges this is the (1−1/e)/2-approximation of Khuller, Moss & Naor (1999).
`greedy_bundle`   : like `greedy`, but a move may also be a *bundle*: start an engine group and add
                    the rules of that group that a greedy pass inside the group picks. This lets the
                    heuristic pay a large fixed charge once for several rules, which single-rule moves
                    undervalue.
"""
from __future__ import annotations

import time

import numpy as np

from .instance import Instance
from .milp import Solution


class _State:
    """Coverage counters, so marginal gains cost O(|fires(r)|)."""

    def __init__(self, inst: Instance, lam: float):
        self.inst, self.lam = inst, lam
        self.count = np.zeros(inst.n_cases, dtype=int)
        self.signed = np.where(inst.case_real, inst.weight, -lam * inst.weight)
        self.sel: list[int] = []
        self.tools: set[int] = set()
        self.groups: set[int] = set()
        self.cost = 0.0

    def gain(self, r) -> float:
        f = self.inst.fires[r]
        return float(self.signed[f][self.count[f] == 0].sum())

    def add_cost(self, r) -> float:
        i = self.inst
        c = i.rule_cost[r]
        if i.rule_group[r] not in self.groups:
            c += i.group_cost[i.rule_group[r]]
        if i.rule_tool[r] not in self.tools:
            c += i.tool_cost[i.rule_tool[r]]
        return float(c)

    def add(self, r):
        self.cost += self.add_cost(r)
        self.count[self.inst.fires[r]] += 1
        self.sel.append(r)
        self.groups.add(self.inst.rule_group[r])
        self.tools.add(self.inst.rule_tool[r])

    def copy(self):
        s = _State.__new__(_State)
        s.inst, s.lam, s.signed = self.inst, self.lam, self.signed
        s.count, s.sel = self.count.copy(), list(self.sel)
        s.tools, s.groups, s.cost = set(self.tools), set(self.groups), self.cost
        return s


def _ratio(gain, cost):
    return gain / cost if cost > 1e-12 else (np.inf if gain > 0 else -np.inf)


def _greedy_pass(st: _State, budget: float, rules) -> _State:
    remaining = set(rules) - set(st.sel)
    while True:
        best, best_ratio = None, 0.0
        for r in remaining:
            dc = st.add_cost(r)
            if st.cost + dc > budget + 1e-9:
                continue
            g = st.gain(r)
            if g <= 1e-15:
                continue
            q = _ratio(g, dc)
            if best is None or q > best_ratio:
                best, best_ratio = r, q
        if best is None:
            return st
        st.add(best)
        remaining.discard(best)


def _solution(name, inst, st_sel, lam, t0):
    sel = sorted(st_sel)
    return Solution(name, sel, inst.objective(sel, lam), inst.cost(sel), time.perf_counter() - t0)


def greedy(inst: Instance, budget: float, lam: float = 1.0) -> Solution:
    t0 = time.perf_counter()
    st = _greedy_pass(_State(inst, lam), budget, range(inst.n_rules))
    return _solution("Greedy", inst, st.sel, lam, t0)


def greedy_singleton(inst: Instance, budget: float, lam: float = 1.0) -> Solution:
    t0 = time.perf_counter()
    st = _greedy_pass(_State(inst, lam), budget, range(inst.n_rules))
    best_single, best_val = None, -np.inf
    for r in range(inst.n_rules):
        if inst.cost([r]) <= budget + 1e-9:
            v = inst.objective([r], lam)
            if v > best_val:
                best_single, best_val = r, v
    sel = st.sel
    if best_single is not None and best_val > inst.objective(sel, lam):
        sel = [best_single]
    return _solution("Greedy+singleton", inst, sel, lam, t0)


def greedy_bundle(inst: Instance, budget: float, lam: float = 1.0) -> Solution:
    t0 = time.perf_counter()
    st = _State(inst, lam)
    by_group = {g: [r for r in range(inst.n_rules) if inst.rule_group[r] == g] for g in range(len(inst.groups))}
    while True:
        best_state, best_ratio = None, 0.0
        # single-rule moves
        for r in set(range(inst.n_rules)) - set(st.sel):
            dc = st.add_cost(r)
            g = st.gain(r)
            if st.cost + dc <= budget + 1e-9 and g > 1e-15 and (best_state is None or _ratio(g, dc) > best_ratio):
                nxt = st.copy(); nxt.add(r)
                best_state, best_ratio = nxt, _ratio(g, dc)
        # bundle moves: open a group that is not running yet and fill it greedily
        for grp, rules in by_group.items():
            if grp in st.groups:
                continue
            base = inst.objective(st.sel, lam)
            nxt = _greedy_pass(st.copy(), budget, rules)
            if len(nxt.sel) == len(st.sel):
                continue
            g, dc = inst.objective(nxt.sel, lam) - base, nxt.cost - st.cost
            if g > 1e-15 and (best_state is None or _ratio(g, dc) > best_ratio):
                best_state, best_ratio = nxt, _ratio(g, dc)
        if best_state is None:
            break
        st = best_state
    return _solution("Greedy+bundle", inst, st.sel, lam, t0)
