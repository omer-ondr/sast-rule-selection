"""Best-improvement add/drop local search.

A selection S is always prerequisite-closed. Moves:
  add r   : add r together with its missing prerequisites (Instance.closure);
  drop r  : remove r together with every selected rule that (transitively) requires it.
A move is accepted if it keeps the budget and raises f(S) = TPR − λ·FPR, or keeps f and lowers the cost
(the same tie-break as the MILP). Each step takes the best such move; the search stops at a local
optimum, where no single add or drop move improves. (f, −cost) rises strictly at every step, so the
search terminates.

`local_search(inst, B, lam, start)` runs from one start; `local_search_best` runs from the empty set and
from the greedy solution and returns the better result (the variant reported in the experiments).
"""
from __future__ import annotations

import time

import numpy as np

from .greedy import greedy
from .instance import Instance
from .milp import Solution

TOL = 1e-12


class _LS:
    """Coverage counters plus per-tool and per-engine rule counts, so a move is evaluated in O(|fires|)."""

    def __init__(self, inst: Instance, lam: float):
        self.inst = inst
        self.signed = np.where(inst.case_real, inst.weight, -lam * inst.weight)
        self.count = np.zeros(inst.n_cases, dtype=int)
        self.n_group = np.zeros(len(inst.groups), dtype=int)
        self.n_tool = np.zeros(len(inst.tools), dtype=int)
        self.sel: set[int] = set()
        self.cost = 0.0
        self.closure = [inst.closure(r) for r in range(inst.n_rules)]
        self.dependents = [[] for _ in range(inst.n_rules)]  # rules whose closure contains r
        for s in range(inst.n_rules):
            for q in self.closure[s]:
                if q != s:
                    self.dependents[q].append(s)

    # ---- moves -------------------------------------------------------------------------------------
    def add_move(self, r):
        return [q for q in self.closure[r] if q not in self.sel]

    def drop_move(self, r):
        return [r] + [s for s in self.dependents[r] if s in self.sel]

    def _cases(self, move):
        if len(move) == 1:
            f = self.inst.fires[move[0]]
            return f, np.ones(len(f), dtype=int)
        f, k = np.unique(np.concatenate([self.inst.fires[q] for q in move]), return_counts=True)
        return f, k

    def delta(self, move, adding):
        """(Δf, Δcost) of applying the move."""
        i = self.inst
        f, k = self._cases(move)
        if adding:
            df = float(self.signed[f][self.count[f] == 0].sum())
        else:
            df = -float(self.signed[f][self.count[f] == k].sum())
        dc, ng, nt = 0.0, {}, {}
        for q in move:
            g, t = i.rule_group[q], i.rule_tool[q]
            ng[g] = ng.get(g, 0) + 1
            nt[t] = nt.get(t, 0) + 1
            dc += i.rule_cost[q]
        for g, n in ng.items():
            if adding and self.n_group[g] == 0:
                dc += i.group_cost[g]
            if not adding and self.n_group[g] == n:
                dc += i.group_cost[g]
        for t, n in nt.items():
            if adding and self.n_tool[t] == 0:
                dc += i.tool_cost[t]
            if not adding and self.n_tool[t] == n:
                dc += i.tool_cost[t]
        return df, (dc if adding else -dc)

    def apply(self, move, adding, dc):
        s = 1 if adding else -1
        for q in move:
            self.count[self.inst.fires[q]] += s
            self.n_group[self.inst.rule_group[q]] += s
            self.n_tool[self.inst.rule_tool[q]] += s
            (self.sel.add if adding else self.sel.discard)(q)
        self.cost += dc


def _run(inst: Instance, budget: float, lam: float, start) -> list[int]:
    st = _LS(inst, lam)
    if start:
        sel = set()
        for r in start:  # make the start prerequisite-closed
            sel.update(st.closure[r])
        st.apply(sorted(sel), True, inst.cost(sel))
    while True:
        best = None  # (Δf, −Δcost, move, adding, Δcost)
        for r in range(inst.n_rules):
            adding = r not in st.sel
            move = st.add_move(r) if adding else st.drop_move(r)
            df, dc = st.delta(move, adding)
            if st.cost + dc > budget + 1e-9:
                continue
            improves = df > TOL or (df >= -TOL and dc < -1e-9)
            if improves and (best is None or (df, -dc) > (best[0], best[1])):
                best = (df, -dc, move, adding, dc)
        if best is None:
            return sorted(st.sel)
        st.apply(best[2], best[3], best[4])


def local_search(inst: Instance, budget: float, lam: float = 1.0, start=None,
                 name: str = "Local search") -> Solution:
    t0 = time.perf_counter()
    sel = _run(inst, budget, lam, start or [])
    return Solution(name, sel, inst.objective(sel, lam), inst.cost(sel), time.perf_counter() - t0)


def local_search_best(inst: Instance, budget: float, lam: float = 1.0) -> Solution:
    """Best of the runs from the empty set and from the greedy solution (time includes greedy)."""
    t0 = time.perf_counter()
    g = greedy(inst, budget, lam)
    runs = [_run(inst, budget, lam, []), _run(inst, budget, lam, g.selected)]
    sel = max(runs, key=lambda s: (inst.objective(s, lam), -inst.cost(s)))
    return Solution("Local search", sel, inst.objective(sel, lam), inst.cost(sel), time.perf_counter() - t0)
