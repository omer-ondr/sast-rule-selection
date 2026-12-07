"""Compare our matching (src/data) with the official BenchmarkUtils scorecard, test case by test case.

Our side: the full-run findings of each tool, matched with src.data.candidates.match_findings, restricted
to the candidate units (the instance), and B1-per-tool scores from instance.json.
Writes results/official_scorecard/comparison.csv.  Run: python scripts/check/compare_scorecard.py
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, ".")
from src.data.candidates import EXPECTED, match_findings  # noqa: E402
from src.data.parsers import load_expected, parse_codeql, parse_semgrep, parse_spotbugs  # noqa: E402

D = Path("results/official_scorecard")
OFFICIAL = {"semgrep": "Semgrep_v1.188.0", "spotbugs": "SBwFindSecBugs_v1.14.0", "codeql": "CodeQL_v2.27.6"}
RAW = {"semgrep": (parse_semgrep, "data/raw/semgrep/all.json.gz"),
       "spotbugs": (parse_spotbugs, "data/raw/spotbugs/all.xml.gz"),
       "codeql": (parse_codeql, "data/raw/codeql/all.sarif.gz")}


def score(hit, exp):
    s = [g[g.real].hit.mean() - g[~g.real].hit.mean() for _, g in exp.assign(hit=hit).groupby("category")]
    tpr = [g[g.real].hit.mean() for _, g in exp.assign(hit=hit).groupby("category")]
    fpr = [g[~g.real].hit.mean() for _, g in exp.assign(hit=hit).groupby("category")]
    return sum(tpr) / len(tpr), sum(fpr) / len(fpr), sum(s) / len(s)


exp = load_expected(EXPECTED)
rows = []
for tool, name in OFFICIAL.items():
    off = pd.read_csv(D / f"Benchmark_v1.2_Scorecard_for_{name}.csv", comment="#", header=None,
                      names=["test", "cat", "cwe", "real", "identified", "pf"], skipinitialspace=True)
    off["test_id"] = off.test.str[-5:].astype(int)
    off_hit = exp.test_id.isin(off[off.identified.astype(str).str.strip().str.lower() == "true"].test_id)
    parse, path = RAW[tool]
    f = parse(path)
    if "pattern" in f.columns:
        f["unit"] = f["pattern"]
    ours = exp.test_id.isin(match_findings(f, exp).test_id)
    t1, f1, s1 = score(off_hit, exp)
    t2, f2, s2 = score(ours, exp)
    rows.append({"tool": tool, "official_tpr": t1, "official_fpr": f1, "official_score": s1,
                 "ours_tpr": t2, "ours_fpr": f2, "ours_score": s2,
                 "cases_differing": int((off_hit != ours).sum())})
out = pd.DataFrame(rows)
out.to_csv(D / "comparison.csv", index=False)
print(out.round(4).to_string(index=False))
