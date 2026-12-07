"""Parsers, official-scorecard CWE matching and the instance builder's matching step (PROJECT_SPEC §7).

Fixtures are tiny hand-written tool outputs; expected values were derived by hand from the
BenchmarkUtils rules cited in src/data/cwe.py.
"""
import gzip
import json

import pandas as pd
import pytest

from src.data import cwe
from src.data.candidates import match_findings
from src.data.parsers import (load_expected, parse_codeql, parse_pmd, parse_semgrep, parse_spotbugs,
                              semgrep_rule_id)
from src.data.parsers import test_number as tc_number  # not named test_*: pytest would collect it

EXPECTED_CSV = """# test name, category, real vulnerability, cwe, Benchmark version: 1.2, 2016-06-1
BenchmarkTest00001,pathtraver,true,22
BenchmarkTest00002,sqli,false,89
BenchmarkTest00003,hash,true,328
BenchmarkTest00004,crypto,false,327
"""


@pytest.fixture
def expected(tmp_path):
    p = tmp_path / "expected.csv"
    p.write_text(EXPECTED_CSV)
    return load_expected(p)


def test_test_number():
    assert tc_number("src/main/java/org/owasp/benchmark/testcode/BenchmarkTest00042.java") == 42
    assert tc_number("BenchmarkTest01234$1") == 1234
    assert tc_number("Utils.java") is None


def test_load_expected(expected):
    assert list(expected.test_id) == [1, 2, 3, 4]
    assert list(expected.real) == [True, False, True, False]
    assert list(expected.cwe) == [22, 89, 328, 327]


@pytest.mark.parametrize("raw,expected_cwe", [
    ("CWE-89: SQL Injection", 89), (["CWE-23: Relative Path Traversal", "CWE-22"], 22),
    ("CWE-326: Inadequate Encryption Strength", 327), ("CWE-338: Weak PRNG", 330),
    ("CWE-1004: Cookie without HttpOnly", 1004), (None, None), ("no number", None),
])
def test_semgrep_cwe(raw, expected_cwe):
    assert cwe.semgrep_cwe(raw) == expected_cwe


@pytest.mark.parametrize("cweid,abbrev,expected_cwe", [
    ("36", None, 22), ("326", None, 327), ("79", "SECXSS1", 79), (None, "SECPR", 330),
    (None, "SECSP", 0), (None, "UNKNOWN", 0),
])
def test_spotbugs_cwe(cweid, abbrev, expected_cwe):
    assert cwe.spotbugs_cwe(cweid, abbrev) == expected_cwe


def test_codeql_cwe_and_match():
    assert cwe.codeql_rule_cwe(["security", "external/cwe/cwe-089", "external/cwe/cwe-564"]) == 89
    assert cwe.codeql_rule_cwe(["external/cwe/cwe-335"]) == 330
    assert cwe.codeql_rule_cwe(["security"]) is None
    assert cwe.matches("codeql", 327, 328)          # CodeQL special case in BenchmarkScore.compare
    assert not cwe.matches("semgrep", 327, 328)
    assert cwe.matches("semgrep", 89, 564)


def test_parse_semgrep_and_match(tmp_path, expected):
    data = {"results": [
        {"check_id": "opt.semgrep-rules.java.a.rule-x", "path": "src/x/BenchmarkTest00001.java",
         "extra": {"metadata": {"cwe": ["CWE-23: Relative Path Traversal"]}}},
        {"check_id": "opt.semgrep-rules.java.a.rule-y", "path": "src/x/BenchmarkTest00002.java",
         "extra": {"metadata": {"cwe": "CWE-79: XSS"}}},          # wrong CWE for a sqli case
        {"check_id": "opt.semgrep-rules.java.a.rule-z", "path": "src/x/Helper.java",
         "extra": {"metadata": {"cwe": "CWE-89"}}},               # not a test case
    ], "errors": []}
    p = tmp_path / "s.json.gz"
    with gzip.open(p, "wt") as f:
        json.dump(data, f)
    df = parse_semgrep(p)
    assert list(df.unit) == ["java.a.rule-x", "java.a.rule-y"]
    m = match_findings(df, expected)
    assert list(zip(m.unit, m.test_id, m.real)) == [("java.a.rule-x", 1, True)]
    assert semgrep_rule_id("opt.semgrep-rules.java.b.c") == "java.b.c"


def test_parse_spotbugs_security_only(tmp_path, expected):
    xml = """<BugCollection version="4.10.5">
      <BugInstance type="SQL_INJECTION_JDBC" category="SECURITY" cweid="89" abbrev="SECSQLIJDBC">
        <Class classname="org.owasp.benchmark.testcode.BenchmarkTest00002"/></BugInstance>
      <BugInstance type="DM_DEFAULT_ENCODING" category="I18N" cweid="89" abbrev="Dm">
        <Class classname="org.owasp.benchmark.testcode.BenchmarkTest00002"/></BugInstance>
      <BugInstance type="WEAK_MESSAGE_DIGEST_MD5" category="SECURITY" cweid="328" abbrev="SECWMD">
        <Class classname="org.owasp.benchmark.testcode.BenchmarkTest00003$Inner"/></BugInstance>
    </BugCollection>"""
    p = tmp_path / "b.xml"
    p.write_text(xml)
    df = parse_spotbugs(p)
    assert list(df.pattern) == ["SQL_INJECTION_JDBC", "WEAK_MESSAGE_DIGEST_MD5"]
    df["unit"] = df["pattern"]
    m = match_findings(df, expected)
    assert sorted(zip(m.test_id, m.real)) == [(2, False), (3, True)]


def test_parse_codeql(tmp_path, expected):
    sarif = {"runs": [{"tool": {"driver": {"name": "CodeQL", "rules": [
        {"id": "java/weak-cryptographic-algorithm",
         "properties": {"tags": ["security", "external/cwe/cwe-327", "external/cwe/cwe-328"]}}]}},
        "results": [
            {"ruleId": "java/weak-cryptographic-algorithm",
             "locations": [{"physicalLocation": {"artifactLocation": {"uri": "a/BenchmarkTest00003.java"}}}]},
            {"ruleId": "java/weak-cryptographic-algorithm",
             "locations": [{"physicalLocation": {"artifactLocation": {"uri": "a/BenchmarkTest00004.java"}}}]},
        ]}]}
    p = tmp_path / "c.sarif"
    p.write_text(json.dumps(sarif))
    df = parse_codeql(p)
    assert list(df.cwe) == [327, 327]
    m = match_findings(df, expected)          # 327 counts on the hash case (328) for CodeQL only
    assert sorted(zip(m.test_id, m.real)) == [(3, True), (4, False)]


def test_parse_pmd_never_matches(tmp_path, expected):
    xml = """<?xml version="1.0"?><pmd xmlns="http://pmd.sourceforge.net/report/2.0.0" version="7.30.0">
      <file name="/x/BenchmarkTest00001.java"><violation rule="HardCodedCryptoKey">k</violation></file></pmd>"""
    p = tmp_path / "p.xml"
    p.write_text(xml)
    df = parse_pmd(p)
    assert list(df.unit) == ["HardCodedCryptoKey"] and list(df.test_id) == [1]
    assert match_findings(df, expected).empty
