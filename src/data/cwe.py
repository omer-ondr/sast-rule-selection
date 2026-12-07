"""CWE handling, replicating the official OWASP BenchmarkUtils scorecard.

Source: OWASP-Benchmark/BenchmarkUtils @ 95344dd, plugin/src/main/java/org/owasp/benchmarkutils/score/
  - parsers/SemgrepReader.java  (translate)
  - parsers/FindbugsReader.java (parseFindBugsBug, figureCWE)
  - parsers/PMDReader.java      (figureCWE: no PMD rule maps to a Benchmark CWE)
  - BenchmarkScore.java          (compare: a finding matches iff its CWE equals the test case CWE)

Only the parts that can change the match for the 11 Benchmark categories are replicated; any other
CWE is kept "as is" (as the official readers do) and therefore never matches.
"""

# The 11 categories of OWASP Benchmark for Java 1.2 and their CWE.
CATEGORY_CWE = {
    "pathtraver": 22,
    "cmdi": 78,
    "xss": 79,
    "sqli": 89,
    "ldapi": 90,
    "crypto": 327,
    "hash": 328,
    "weakrand": 330,
    "trustbound": 501,
    "securecookie": 614,
    "xpathi": 643,
}
BENCHMARK_CWES = frozenset(CATEGORY_CWE.values())

# SemgrepReader.translate(): only the cases that return a Benchmark CWE.
_SEMGREP_TRANSLATE = {
    22: 22, 23: 22, 36: 22,
    78: 78,
    79: 79,
    89: 89,
    90: 90,
    326: 327, 327: 327, 329: 327,
    328: 328,
    330: 330, 338: 330,
    501: 501,
    614: 614,
    643: 643,
}


def semgrep_cwe(cwe_metadata):
    """CWE of a Semgrep finding, as BenchmarkUtils computes it.

    `cwe_metadata` is the rule's `metadata.cwe`: a string such as "CWE-89: Improper ..." or a list of
    such strings, of which only the first is used. Returns None when there is no parseable CWE.
    """
    if not cwe_metadata:
        return None
    first = cwe_metadata[0] if isinstance(cwe_metadata, list) else cwe_metadata
    try:
        num = int(first.split(":")[0].split("-")[1])
    except (IndexError, ValueError):
        return None
    return _SEMGREP_TRANSLATE.get(num, num)


# FindbugsReader.figureCWE(): fallback on the bug abbreviation when there is no cweid attribute.
_FINDBUGS_ABBREV_CWE = {
    "SECIC": 614, "SECCU": 0, "SECHOC": 0, "SECSQLIHIB": 564, "SECSQLIJDO": 89, "SECSQLIJPA": 89,
    "SECSQLISPRJDBC": 89, "SECSQLIJDBC": 89, "SECLDAPI": 90, "SECXPI": 643, "SECCI": 78,
    "SECPR": 330, "SECDU": 327, "CIPINT": 327, "PADORA": 327, "STAIV": 329, "SECWMD": 328,
    "SECPTO": 22, "SECPTI": 22, "SECXRW": 79, "SECXSS1": 79, "SECXSS2": 79, "SECXXEDOC": 611,
    "SECXXEREAD": 611, "SECXXESAX": 611, "SECSP": 0, "SECSH": 0, "SECSHR": 0, "SECSSQ": 0,
    "SECSC": 0, "SECJRS": 0, "SECOPFP": 0, "SECHPP": 235, "SECUNI": 0, "SECWF": 0,
}


def spotbugs_cwe(cweid, abbrev):
    """CWE of a SpotBugs/FindSecBugs BugInstance (SECURITY category only), as BenchmarkUtils computes it."""
    if cweid:
        if cweid in ("23", "36"):
            return 22
        if cweid == "326":
            return 327
        return int(cweid)
    return _FINDBUGS_ABBREV_CWE.get(abbrev, 0)


def pmd_cwe(rule):
    """PMDReader.figureCWE(): no PMD rule is mapped to a Benchmark CWE (all return 0)."""
    return 0


# CodeQLReader (sarif/CodeQLReader.java + SarifReader.java): the rule's CWE is the first number in its
# first tag containing "cwe" (e.g. "external/cwe/cwe-089" -> 89), then mapCwe().
_CODEQL_MAP = {94: 78, 335: 330}


def codeql_rule_cwe(tags):
    """CWE of a CodeQL rule from its SARIF tags, or None if no tag mentions a CWE."""
    import re
    for tag in tags or []:
        t = tag.lower()
        if "cwe" in t:
            m = re.search(r"\d+", t)
            if m:
                n = int(m.group(0))
                return _CODEQL_MAP.get(n, n)
    return None


def matches(tool, finding_cwe, expected_cwe):
    """BenchmarkScore.compare(): does a finding with `finding_cwe` count for a test case of `expected_cwe`?"""
    if finding_cwe == expected_cwe:
        return True
    if expected_cwe == 564 and finding_cwe == 89:
        return True
    # "CodeQL doesn't distinguish different kinds of weak algorithm": 327 also counts for 328.
    if tool == "codeql" and expected_cwe == 328 and finding_cwe == 327:
        return True
    return False
