"""Baselines without optimization (PROJECT_SPEC §5).

B1  all rules of all tools (every unit of the instance)
B2  each tool alone with its default rule set:
      Semgrep   p/security-audit (rule ids in data/raw/defaults/), the Benchmark's own Semgrep config
      SpotBugs  default SpotBugs detectors without FindSecBugs (core detectors)
      SpotBugs+FindSecBugs  all SpotBugs units
      CodeQL    java-security-extended (all CodeQL units; the candidates come from that suite)
      PMD       no unit can match a Benchmark CWE: score 0 (reported from the raw run)
B3  union of the default rule sets
B4  strong heuristic: keep each rule whose own score contribution (TPR − λ·FPR, alone) is positive,
    then, while over budget, drop the rule with the lowest contribution per own cost.
"""
from __future__ import annotations

import time
from pathlib import Path

from .instance import Instance
from .milp import Solution

SEMGREP_DEFAULT_IDS = Path("data/raw/defaults/semgrep_security-audit_ids.txt")


def _semgrep_default_ids() -> set[str]:
    ids = set()
    for line in SEMGREP_DEFAULT_IDS.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(".")
        # registry id = <path>.<rule id> where the file is named after the rule: drop the repetition
        if len(parts) > 1 and parts[-1] == parts[-2]:
            parts = parts[:-1]
        ids.add(".".join(parts))
    return ids


def default_sets(inst: Instance) -> dict[str, list[int]]:
    tool_of = [inst.tools[t] for t in inst.rule_tool]
    sg_default = _semgrep_default_ids()
    sets = {
        "Semgrep (p/security-audit)": [r for r, name in enumerate(inst.rules)
                                       if tool_of[r] == "semgrep" and name in sg_default],
        "SpotBugs (core)": [r for r, name in enumerate(inst.rules)
                            if tool_of[r] == "spotbugs" and name.startswith("edu.umd.cs.findbugs.")],
        "SpotBugs+FindSecBugs": [r for r in range(inst.n_rules) if tool_of[r] == "spotbugs"],
        "CodeQL (security-extended)": [r for r in range(inst.n_rules) if tool_of[r] == "codeql"],
    }
    return sets


def _sol(name, inst, sel, lam, t0):
    sel = sorted(set(sel))
    return Solution(name, sel, inst.objective(sel, lam), inst.cost(sel), time.perf_counter() - t0)


def b1_all(inst: Instance, lam=1.0) -> Solution:
    return _sol("B1 all rules", inst, range(inst.n_rules), lam, time.perf_counter())


def b2_each_tool(inst: Instance, lam=1.0) -> list[Solution]:
    t0 = time.perf_counter()
    return [_sol(f"B2 {name}", inst, sel, lam, t0) for name, sel in default_sets(inst).items()]


def b3_union_defaults(inst: Instance, lam=1.0) -> Solution:
    t0 = time.perf_counter()
    d = default_sets(inst)
    union = set(d["Semgrep (p/security-audit)"]) | set(d["SpotBugs+FindSecBugs"]) | set(d["CodeQL (security-extended)"])
    return _sol("B3 union of defaults", inst, union, lam, t0)


def b4_filter(inst: Instance, budget: float, lam=1.0) -> Solution:
    t0 = time.perf_counter()
    own = {r: inst.objective(inst.closure(r), lam) for r in range(inst.n_rules)}
    sel = sorted({q for r in range(inst.n_rules) if own[r] > 0 for q in inst.closure(r)})
    while sel and inst.cost(sel) > budget + 1e-9:
        worst = min(sel, key=lambda r: own[r] / max(inst.rule_cost[r], 1e-9))
        sel.remove(worst)
        sel = [r for r in sel if all(q in sel for q in inst.requires[r])]  # drop orphans
    return _sol("B4 filter heuristic", inst, sel, lam, t0)
