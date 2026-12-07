"""Measure scan times of many rule configurations of one tool (PROJECT_SPEC §3.1).

Why: per-rule times are not additive. Rules share analysis engines (e.g. taint / data-flow), so a
single rule run alone costs much more than its share in a full run. We therefore measure:

  kind     what is enabled                     repeats   used for
  -------  ----------------------------------  --------  ---------------------------------------------
  empty    nothing (no-op rule/detector/query)  k_empty  tool start-up cost
  solo     one candidate unit                   k_solo    per-unit cost, what each unit reports (fires)
  subset   a random subset of the candidates    n_subset  fitting/validating the cost model (train/test)
  full     all candidate units                  k_full    upper end of the range, sanity check
  database (CodeQL only) database creation      k_empty   part of CodeQL's fixed cost

All jobs of one tool run in one random (seeded) order after one discarded warm-up run, so slow drift
of the machine does not bias particular configurations. Every run's findings are stored, which
also lets us check that the findings of a configuration are the union of its units' findings.

Usage (inside the container):  python -m src.data.measure_costs --tool semgrep|spotbugs|codeql
Outputs (data/raw/costs/):  <tool>_runs.csv, <tool>_findings.csv.gz
"""
from __future__ import annotations

import argparse
import random
import shutil
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

from . import candidates, runner
from .parsers import parse_codeql, parse_semgrep, parse_spotbugs

OUT_DIR = Path("data/raw/costs")

TOOLS = {
    "semgrep": (runner.run_semgrep, parse_semgrep),
    "spotbugs": (runner.run_spotbugs, parse_spotbugs),
    "codeql": (runner.run_codeql, parse_codeql),
}


def spotbugs_engines(xml_path) -> list[str]:
    """Analysis components that did work in a SpotBugs run (from FindBugsProfile)."""
    names = []
    for _, el in ET.iterparse(str(xml_path), events=("end",)):
        if el.tag == "ClassProfile" and int(el.get("totalMilliseconds", "0")) > 0:
            names.append(el.get("name"))
        if el.tag not in ("ClassProfile",):
            el.clear()
    return sorted(set(names))


def make_jobs(units, k_empty, k_solo, n_subset, k_full, test_frac, rng):
    jobs = [{"kind": "empty", "units": (), "rep": r} for r in range(k_empty)]
    jobs += [{"kind": "solo", "units": (u,), "rep": r} for u in units for r in range(k_solo)]
    n_test = round(n_subset * test_frac)
    for i in range(n_subset):
        size = rng.randint(2, max(2, len(units) - 1))
        jobs.append({"kind": "subset", "units": tuple(sorted(rng.sample(units, size))), "rep": 0,
                     "split": "test" if i < n_test else "train"})
    jobs += [{"kind": "full", "units": tuple(units), "rep": r} for r in range(k_full)]
    rng.shuffle(jobs)
    return jobs


def measure(tool, k_empty=5, k_solo=3, n_subset=40, k_full=3, test_frac=0.25, seed=20261207):
    run, parse = TOOLS[tool]
    units = list(candidates.candidate_units(tool))
    rng = random.Random(seed)
    jobs = make_jobs(units, k_empty, k_solo, n_subset, k_full, test_frac, rng)
    print(f"[{tool}] {len(units)} candidate units, {len(jobs)} timed runs", flush=True)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f"cost-{tool}-"))
    rows, findings = [], []

    if tool == "codeql":
        for r in range(k_empty):
            wall = runner.codeql_create_db(tmp / "db")
            rows.append({"run_id": f"db{r}", "tool": tool, "kind": "database", "rep": r,
                         "n_units": 0, "units": "", "wall_sec": wall, "split": "", "engines": ""})
            print(f"[{tool}] database rep {r}: {wall:.1f}s", flush=True)

    run([], tmp / "warmup")  # discarded: JIT, OS file cache, CodeQL no-op query compilation
    shutil.rmtree(tmp / "warmup", ignore_errors=True)

    for i, job in enumerate(jobs):
        run_id = f"r{i:04d}"
        wdir = tmp / run_id
        wall, out = run(list(job["units"]), wdir)
        engines = ";".join(spotbugs_engines(out)) if tool == "spotbugs" and job["kind"] == "solo" else ""
        rows.append({"run_id": run_id, "tool": tool, "kind": job["kind"], "rep": job["rep"],
                     "n_units": len(job["units"]), "units": ";".join(job["units"]), "wall_sec": wall,
                     "split": job.get("split", ""), "engines": engines})
        df = parse(out)
        df.insert(0, "run_id", run_id)
        findings.append(df)
        shutil.rmtree(wdir, ignore_errors=True)
        print(f"[{tool}] {i + 1}/{len(jobs)} {job['kind']:6s} n={len(job['units']):2d} {wall:7.2f}s", flush=True)
        # Save as we go: a crash late in a long run must not lose the earlier measurements.
        if (i + 1) % 10 == 0 or i + 1 == len(jobs):
            pd.DataFrame(rows).to_csv(OUT_DIR / f"{tool}_runs.csv", index=False)
            pd.concat(findings, ignore_index=True).to_csv(OUT_DIR / f"{tool}_findings.csv.gz", index=False)

    shutil.rmtree(tmp, ignore_errors=True)
    print(f"[{tool}] done -> {OUT_DIR}/{tool}_runs.csv", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tool", required=True, choices=sorted(TOOLS))
    ap.add_argument("--k-empty", type=int, default=5)
    ap.add_argument("--k-solo", type=int, default=3)
    ap.add_argument("--n-subset", type=int, default=40)
    ap.add_argument("--k-full", type=int, default=3)
    ap.add_argument("--seed", type=int, default=20261207)
    a = ap.parse_args()
    measure(a.tool, a.k_empty, a.k_solo, a.n_subset, a.k_full, seed=a.seed)


if __name__ == "__main__":
    main()
