"""Candidate decision units of each tool, read from the full-rule-set runs in data/raw/.

A unit is a candidate if, in the full run, it reports at least one finding that the official
scorecard would match to a Benchmark test case (TP or FP). Units that never match can only add
cost, so they are not measured. For SpotBugs the unit is the detector; every detector that can
report a matching bug pattern is a candidate (the solo runs then show what it really reports).
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .cwe import matches
from .parsers import (load_expected, parse_codeql, parse_semgrep, parse_spotbugs,
                      spotbugs_detector_map)

RAW = Path("data/raw")
EXPECTED = RAW / "benchmark" / "expectedresults-1.2.csv"
FULL_RUN = {
    "semgrep": (RAW / "semgrep" / "all.json.gz", parse_semgrep),
    "spotbugs": (RAW / "spotbugs" / "all.xml.gz", parse_spotbugs),
    "codeql": (RAW / "codeql" / "all.sarif.gz", parse_codeql),
}


def match_findings(findings: pd.DataFrame, expected: pd.DataFrame) -> pd.DataFrame:
    """Keep the findings that count on their test case; adds columns category, real."""
    m = findings.merge(expected.rename(columns={"cwe": "expected_cwe"}), on="test_id", how="inner")
    keep = [matches(t, c, e) for t, c, e in zip(m["tool"], m["cwe"], m["expected_cwe"])]
    return m[keep].reset_index(drop=True)


def candidate_units(tool: str) -> list[str]:
    path, parse = FULL_RUN[tool]
    matched = match_findings(parse(path), load_expected(EXPECTED))
    if tool == "spotbugs":
        patterns = set(matched["pattern"])
        dm = spotbugs_detector_map()
        return sorted(dm.loc[dm["pattern"].isin(patterns), "detector"].unique())
    return sorted(matched["unit"].unique())
