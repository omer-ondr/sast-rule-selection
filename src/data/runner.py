"""Run one SAST tool with a chosen subset of its decision units and measure wall-clock time.

Used for (a) cost measurement (empty runs and one-unit "solo" runs, PROJECT_SPEC §3.1),
(b) attributing SpotBugs findings to detectors, and (c) experiment E7 (run a selected configuration
and compare its real time with the model's prediction).

All tools run single-threaded. Outputs go to a container-local directory (`workdir`), never to the
bind-mounted host folder, so that host file-system speed does not enter the measured time.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

BENCH = Path(os.environ.get("BENCHMARK_DIR", "/opt/BenchmarkJava"))
SEMGREP_RULES = Path(os.environ.get("SEMGREP_RULES_DIR", "/opt/semgrep-rules"))
SPOTBUGS_HOME = Path(os.environ.get("SPOTBUGS_HOME", "/opt/spotbugs"))
SRC = "src/main/java"
CLASSES = "target/classes"

# A rule that cannot match anything: Semgrep still starts, loads config and walks the targets.
_SEMGREP_NOOP = """rules:
- id: noop-never-matches
  languages: [java]
  severity: INFO
  message: never matches
  pattern: $X.zzzNoSuchMethodZzz($Y)
"""

# A cheap SpotBugs detector that reports nothing relevant: used for the "empty" (fixed-cost) run,
# because SpotBugs needs at least one visitor.
SPOTBUGS_NOOP_DETECTOR = "NoteSuppressedWarnings"


class ToolRunError(RuntimeError):
    pass


def _run(cmd, cwd, log_path):
    """Run cmd, return wall seconds. stdout/stderr go to log_path."""
    with open(log_path, "wb") as log:
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, cwd=cwd, stdout=log, stderr=subprocess.STDOUT)
        wall = time.perf_counter() - t0
    return wall, proc.returncode


# --- Semgrep --------------------------------------------------------------------------------------
def semgrep_rule_file(rule_id: str) -> Path:
    """'java.lang.security.audit.crypto.weak-random' -> <rules>/java/lang/security/audit/crypto/weak-random.yaml"""
    return SEMGREP_RULES / (rule_id.replace(".", "/") + ".yaml")


def run_semgrep(rules, workdir: Path) -> tuple[float, Path]:
    workdir.mkdir(parents=True, exist_ok=True)
    configs = [semgrep_rule_file(r) for r in rules]
    if not configs:
        noop = workdir / "noop.yaml"
        noop.write_text(_SEMGREP_NOOP)
        configs = [noop]
    out = workdir / "semgrep.json"
    cmd = ["semgrep", "scan", "--metrics=off", "--disable-version-check", "--no-git-ignore",
           "--jobs", "1", "--quiet", "--json-output", str(out)]
    for c in configs:
        cmd += ["--config", str(c)]
    cmd.append(SRC)
    wall, rc = _run(cmd, BENCH, workdir / "semgrep.log")
    if rc not in (0, 1) or not out.exists():  # 1 = findings present
        raise ToolRunError(f"semgrep exit {rc}, see {workdir / 'semgrep.log'}")
    return wall, out


# --- SpotBugs + FindSecBugs ----------------------------------------------------------------------
def run_spotbugs(detectors, workdir: Path) -> tuple[float, Path]:
    """detectors: fully qualified detector class names (empty = fixed-cost run)."""
    workdir.mkdir(parents=True, exist_ok=True)
    names = [d.rsplit(".", 1)[-1] for d in detectors] or [SPOTBUGS_NOOP_DETECTOR]
    cp_file = workdir / "auxclasspath.txt"
    cp_file.write_text((BENCH / "classpath.txt").read_text().strip().replace(":", "\n") + "\n")
    out = workdir / "spotbugs.xml"
    cmd = ["spotbugs", "-textui", "-effort:max", "-low", "-maxHeap", "4096",
           "-pluginList", str(SPOTBUGS_HOME / "findsecbugs-plugin.jar"),
           "-auxclasspathFromFile", str(cp_file),
           "-visitors", ",".join(names),
           f"-xml:withMessages={out}", CLASSES]
    wall, rc = _run(cmd, BENCH, workdir / "spotbugs.log")
    if rc != 0 or not out.exists():
        raise ToolRunError(f"spotbugs exit {rc}, see {workdir / 'spotbugs.log'}")
    return wall, out


# --- CodeQL ---------------------------------------------------------------------------------------
CODEQL_DB = Path(os.environ.get("CODEQL_DB", "/tmp/codeql-db"))


def codeql_create_db(workdir: Path, db: Path = CODEQL_DB) -> float:
    """Build the CodeQL database of the Benchmark (part of CodeQL's fixed cost). Returns wall seconds."""
    workdir.mkdir(parents=True, exist_ok=True)
    if db.exists():
        shutil.rmtree(db)
    src = workdir / "bench-src"
    if src.exists():
        shutil.rmtree(src)
    # Build from a copy so that `mvn clean` does not remove the classes the other tools analyse.
    shutil.copytree(BENCH, src, ignore=shutil.ignore_patterns("target"))
    cmd = ["codeql", "database", "create", str(db), "--language=java", "--overwrite",
           "--threads=1", "--ram=6000", "--command=mvn -o -B -q compile -Dspotless.skip=true"]
    wall, rc = _run(cmd, src, workdir / "codeql-db.log")
    if rc != 0:
        raise ToolRunError(f"codeql database create exit {rc}, see {workdir / 'codeql-db.log'}")
    return wall


def run_codeql(queries, workdir: Path, db: Path = CODEQL_DB) -> tuple[float, Path]:
    """queries: query ids (empty = fixed-cost run with a no-op query). Evaluation cache is cleared first,
    so results cached by an earlier run cannot make this run faster."""
    workdir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["codeql", "database", "cleanup", "--cache-cleanup=clear", str(db)],
                   check=True, capture_output=True)
    qs = [codeql_query_path(q) for q in queries] or [str(codeql_noop_query())]
    out = workdir / "codeql.sarif"
    cmd = ["codeql", "database", "analyze", str(db), *qs, "--format=sarifv2.1.0",
           f"--output={out}", "--threads=1", "--ram=6000", "--rerun"]
    wall, rc = _run(cmd, "/tmp", workdir / "codeql.log")
    if rc != 0 or not out.exists():
        raise ToolRunError(f"codeql analyze exit {rc}, see {workdir / 'codeql.log'}")
    return wall, out


CODEQL_SUITE = "codeql/java-queries:codeql-suites/java-security-extended.qls"

_NOOP_QL = """/**
 * @name No-op
 * @description Selects nothing; used to measure CodeQL's fixed cost.
 * @kind problem
 * @problem.severity recommendation
 * @id local/noop
 */

import java

from File f
where none()
select f, "noop"
"""


def codeql_noop_query() -> Path:
    """A query that selects nothing, placed inside the bundled Java query pack so it resolves offline.

    It is compiled on first use (the discarded warm-up run), afterwards it is cached.
    """
    packs = sorted(Path("/opt/codeql/qlpacks/codeql/java-queries").iterdir())
    path = packs[-1] / "local-noop" / "Noop.ql"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_NOOP_QL)
    return path


_QUERY_PATHS: dict[str, str] = {}


def codeql_query_path(query_id: str) -> str:
    """'.ql' file of a query id (e.g. 'java/sql-injection') among the queries of the security suite."""
    if not _QUERY_PATHS:
        res = subprocess.run(["codeql", "resolve", "queries", "--format=json", CODEQL_SUITE],
                             check=True, capture_output=True, text=True)
        for p in json.loads(res.stdout):
            m = re.search(r"@id\s+(\S+)", Path(p).read_text(errors="replace"))
            if m:
                _QUERY_PATHS.setdefault(m.group(1), p)
    return _QUERY_PATHS[query_id]
