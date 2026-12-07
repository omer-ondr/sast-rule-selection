"""In-memory problem instance shared by all solvers (MILP, LP relaxation, greedy, baselines).

Objective (PROJECT_SPEC §4), for a set S of enabled rules:
    f(S) = Σ_c w_c^+ · |P_c ∩ cov(S)|  −  λ Σ_c w_c^- · |N_c ∩ cov(S)|
with per-case weights w_i = 1/(|C|·|P_c|) for positives and 1/(|C|·|N_c|) for negatives, so that with
λ = 1, f(S) is exactly the official OWASP Benchmark score (mean over categories of TPR_c − FPR_c).
Cost of S (hierarchical fixed charge):  Σ_{t used} a_t + Σ_{g used} b_g + Σ_{r∈S} c_r.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


@dataclass
class Instance:
    rules: list[str]
    rule_tool: list[int]          # index into tools
    rule_group: list[int]         # index into groups
    rule_cost: np.ndarray
    tools: list[str]
    tool_cost: np.ndarray
    groups: list[str]
    group_tool: list[int]
    group_cost: np.ndarray
    case_ids: np.ndarray          # Benchmark test numbers (or synthetic ids)
    case_real: np.ndarray         # bool
    case_cat: np.ndarray          # int category index
    categories: list[str]
    fires: list[np.ndarray]       # fires[r] = indices into cases
    requires: list[list[int]] | None = None  # requires[r] = rules that must be on for r to report
    weight: np.ndarray = field(init=False)  # per-case objective weight (positive number)

    def __post_init__(self):
        if self.requires is None:
            self.requires = [[] for _ in self.rules]
        n_cat = len(self.categories)
        self.weight = np.zeros(len(self.case_ids))
        for c in range(n_cat):
            pos = (self.case_cat == c) & self.case_real
            neg = (self.case_cat == c) & ~self.case_real
            if pos.any():
                self.weight[pos] = 1.0 / (n_cat * pos.sum())
            if neg.any():
                self.weight[neg] = 1.0 / (n_cat * neg.sum())
        self.fired_by = [[] for _ in self.case_ids]  # case -> rules
        for r, cs in enumerate(self.fires):
            for i in cs:
                self.fired_by[i].append(r)

    # --- sizes ---
    @property
    def n_rules(self):
        return len(self.rules)

    @property
    def n_cases(self):
        return len(self.case_ids)

    # --- evaluation of a rule set ---
    def covered(self, sel) -> np.ndarray:
        """Cases reported by the enabled rules; a rule whose prerequisites are off reports nothing."""
        sel = set(sel)
        cov = np.zeros(self.n_cases, dtype=bool)
        for r in sel:
            if all(q in sel for q in self.requires[r]):
                cov[self.fires[r]] = True
        return cov

    def closure(self, r) -> list[int]:
        """r together with its prerequisites (recursively)."""
        out, stack = [], [r]
        while stack:
            q = stack.pop()
            if q not in out:
                out.append(q)
                stack += self.requires[q]
        return out

    def objective(self, sel, lam: float = 1.0) -> float:
        cov = self.covered(sel)
        return float(self.weight[cov & self.case_real].sum() - lam * self.weight[cov & ~self.case_real].sum())

    def tpr_fpr(self, sel) -> tuple[float, float]:
        """Category-averaged TPR and FPR (the official definitions)."""
        cov = self.covered(sel)
        return (float(self.weight[cov & self.case_real].sum()),
                float(self.weight[cov & ~self.case_real].sum()))

    def cost(self, sel) -> float:
        sel = list(sel)
        tools = {self.rule_tool[r] for r in sel}
        groups = {self.rule_group[r] for r in sel}
        return float(self.tool_cost[list(tools)].sum() + self.group_cost[list(groups)].sum()
                     + self.rule_cost[sel].sum())

    def full_cost(self) -> float:
        return self.cost(range(self.n_rules))

    # --- restriction to a subset of cases (train/test split, E4) ---
    def restrict_cases(self, mask: np.ndarray) -> "Instance":
        idx = np.flatnonzero(mask)
        remap = -np.ones(self.n_cases, dtype=int)
        remap[idx] = np.arange(len(idx))
        fires = [remap[f[mask[f]]] for f in self.fires]
        return Instance(self.rules, self.rule_tool, self.rule_group, self.rule_cost, self.tools,
                        self.tool_cost, self.groups, self.group_tool, self.group_cost,
                        self.case_ids[idx], self.case_real[idx], self.case_cat[idx], self.categories, fires,
                        [list(q) for q in self.requires])


def load(path="data/processed/instance.json") -> Instance:
    d = json.loads(Path(path).read_text())
    tools = sorted(d["tools"])
    groups = sorted(d["groups"])
    rules = sorted(d["rules"], key=lambda r: (d["rules"][r]["tool"], r))
    cases = d["cases"]
    categories = sorted({c["category"] for c in cases})
    pos = {c["id"]: k for k, c in enumerate(cases)}
    return Instance(
        rules=rules,
        rule_tool=[tools.index(d["rules"][r]["tool"]) for r in rules],
        rule_group=[groups.index(d["rules"][r]["group"]) for r in rules],
        rule_cost=np.array([d["rules"][r]["cost_sec"] for r in rules]),
        tools=tools,
        tool_cost=np.array([d["tools"][t]["fixed_cost_sec"] for t in tools]),
        groups=groups,
        group_tool=[tools.index(d["groups"][g]["tool"]) for g in groups],
        group_cost=np.array([d["groups"][g]["cost_sec"] for g in groups]),
        case_ids=np.array([c["id"] for c in cases]),
        case_real=np.array([c["real"] for c in cases]),
        case_cat=np.array([categories.index(c["category"]) for c in cases]),
        categories=categories,
        fires=[np.array(sorted(pos[i] for i in d["fires"][r]), dtype=int) for r in rules],
        requires=[[rules.index(q) for q in d.get("requires", {}).get(r, [])] for r in rules],
    )
