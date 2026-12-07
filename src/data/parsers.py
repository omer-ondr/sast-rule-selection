"""Parse raw tool outputs and the Benchmark ground truth into flat tables.

Every parser returns one row per (decision unit, test case) pair that the tool reported on a
Benchmark test case file, with the CWE computed exactly as the official scorecard does
(see src/data/cwe.py). Matching to the ground truth happens in build_instance.py.
"""
from __future__ import annotations

import gzip
import json
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pandas as pd

from .cwe import pmd_cwe, semgrep_cwe, spotbugs_cwe

_TEST_RE = re.compile(r"BenchmarkTest(\d{5})")


def test_number(name: str) -> int | None:
    """Benchmark test-case number from a path or class name, e.g. '.../BenchmarkTest00042.java' -> 42."""
    m = _TEST_RE.search(name)
    return int(m.group(1)) if m else None


def _open(path):
    path = str(path)
    return gzip.open(path, "rb") if path.endswith(".gz") else open(path, "rb")


# --- ground truth ---------------------------------------------------------------------------------
def load_expected(path) -> pd.DataFrame:
    """expectedresults-1.2.csv -> columns test_id, category, real (bool), cwe."""
    df = pd.read_csv(path, comment=None, skiprows=1, header=None,
                     names=["name", "category", "real", "cwe"], skipinitialspace=True)
    df["test_id"] = df["name"].map(test_number)
    df["real"] = df["real"].astype(str).str.strip().str.lower().eq("true")
    df["cwe"] = df["cwe"].astype(int)
    return df[["test_id", "category", "real", "cwe"]].sort_values("test_id").reset_index(drop=True)


# --- Semgrep --------------------------------------------------------------------------------------
def semgrep_rule_id(check_id: str) -> str:
    """Strip the local path prefix Semgrep adds to rules loaded from a directory.

    'opt.semgrep-rules.java.lang.security.audit.x.x' -> 'java.lang.security.audit.x.x'
    """
    return re.sub(r"^.*?semgrep-rules\.", "", check_id)


def parse_semgrep(path) -> pd.DataFrame:
    """Semgrep JSON -> columns tool, unit, test_id, cwe (unit = rule id)."""
    with _open(path) as f:
        data = json.load(f)
    rows = []
    for r in data["results"]:
        tid = test_number(os.path.basename(r["path"]))
        if tid is None:
            continue
        cwe = semgrep_cwe(r["extra"].get("metadata", {}).get("cwe"))
        rows.append(("semgrep", semgrep_rule_id(r["check_id"]), tid, cwe))
    return pd.DataFrame(rows, columns=["tool", "unit", "test_id", "cwe"])


# --- SpotBugs + FindSecBugs -----------------------------------------------------------------------
def spotbugs_detector_map(spotbugs_home=None) -> pd.DataFrame:
    """bug pattern -> detector class, read from findbugs.xml inside the SpotBugs and FindSecBugs jars.

    Columns: pattern, detector, plugin ('spotbugs' or 'findsecbugs'), default_enabled.
    A pattern reported by several detectors appears once per detector.
    """
    home = Path(spotbugs_home or os.environ.get("SPOTBUGS_HOME", "/opt/spotbugs"))
    jars = {"spotbugs": home / "lib" / "spotbugs.jar", "findsecbugs": home / "findsecbugs-plugin.jar"}
    rows = []
    for plugin, jar in jars.items():
        with zipfile.ZipFile(jar) as z:
            root = ET.fromstring(z.read("findbugs.xml"))
        for d in root.iter("Detector"):
            enabled = d.get("disabled", "false") != "true" and d.get("hidden", "false") != "true"
            for pattern in filter(None, (p.strip() for p in d.get("reports", "").split(","))):
                rows.append((pattern, d.get("class"), plugin, enabled))
    return pd.DataFrame(rows, columns=["pattern", "detector", "plugin", "default_enabled"])


def parse_spotbugs(path) -> pd.DataFrame:
    """SpotBugs XML -> columns tool, pattern, test_id, cwe.

    As in the official FindbugsReader, only BugInstances of category SECURITY count; the test case is
    taken from the primary Class element.
    """
    rows = []
    with _open(path) as f:
        for _, el in ET.iterparse(f, events=("end",)):
            if el.tag != "BugInstance":
                continue
            if el.get("category") == "SECURITY":
                cls = el.find("Class")
                tid = test_number(cls.get("classname").rsplit(".", 1)[-1]) if cls is not None else None
                if tid is not None:
                    cwe = spotbugs_cwe(el.get("cweid"), el.get("abbrev"))
                    rows.append(("spotbugs", el.get("type"), tid, cwe))
            el.clear()
    return pd.DataFrame(rows, columns=["tool", "pattern", "test_id", "cwe"])


# --- PMD ------------------------------------------------------------------------------------------
def parse_pmd(path) -> pd.DataFrame:
    """PMD XML -> columns tool, unit, test_id, cwe (unit = rule name)."""
    rows = []
    ns_strip = re.compile(r"^\{.*\}")
    with _open(path) as f:
        current = None
        for event, el in ET.iterparse(f, events=("start", "end")):
            tag = ns_strip.sub("", el.tag)
            if event == "start" and tag == "file":
                current = test_number(os.path.basename(el.get("name", "")))
            elif event == "end" and tag == "violation":
                if current is not None:
                    rule = el.get("rule")
                    rows.append(("pmd", rule, current, pmd_cwe(rule)))
                el.clear()
    return pd.DataFrame(rows, columns=["tool", "unit", "test_id", "cwe"])


# --- CodeQL ---------------------------------------------------------------------------------------
def parse_codeql(path) -> pd.DataFrame:
    """CodeQL SARIF -> columns tool, unit, test_id, cwe (unit = query id, e.g. 'java/sql-injection')."""
    from .cwe import codeql_rule_cwe

    with _open(path) as f:
        data = json.load(f)
    rows = []
    for run in data["runs"]:
        tool = run["tool"]
        rules = list(tool["driver"].get("rules", []))
        for ext in tool.get("extensions", []):
            rules += ext.get("rules", [])
        cwe_of = {}
        for r in rules:
            if r["id"] not in cwe_of:
                cwe_of[r["id"]] = codeql_rule_cwe(r.get("properties", {}).get("tags"))
        for res in run.get("results", []):
            try:
                uri = res["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
            except (KeyError, IndexError):
                continue
            tid = test_number(os.path.basename(uri))
            cwe = cwe_of.get(res["ruleId"])
            if tid is not None and cwe is not None:
                rows.append(("codeql", res["ruleId"], tid, cwe))
    return pd.DataFrame(rows, columns=["tool", "unit", "test_id", "cwe"])
