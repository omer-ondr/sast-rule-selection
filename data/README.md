# Data

## OWASP Benchmark for Java
- Version **1.2**, commit `cf1a3e951c25e07dee587d5d6f5474f22f81928c` of
  https://github.com/OWASP-Benchmark/BenchmarkJava (pinned in `docker/Dockerfile`).
- Ground truth: `expectedresults-1.2.csv` inside the Benchmark checkout (`/opt/BenchmarkJava` in the image).
  Verified: **2,740 test cases** (2,740 `BenchmarkTest*.java` files), 11 CWE categories.
- Built with Maven inside the image (`target/classes`, used by SpotBugs; dependency classpath in
  `/opt/BenchmarkJava/classpath.txt`).

## Tool runs (`data/raw/`)
Produced by `make tools` (`scripts/run_tools/`). Every tool runs **single-threaded**, inside the
container (4 CPUs, 8 GB limit), writing to container-local disk first and copying at the end, so that
host file-system speed does not enter the measured times. Outputs are gzip-compressed.

| Tool | Rule set | Output | Wall time (s) | Findings | Distinct rules firing |
|---|---|---|---|---|---|
| Semgrep 1.188.0 | all 126 Java rule files of `semgrep-rules` @ `a5ad171` | `semgrep/all.json.gz` (+ SARIF), with `--time` per-file × per-rule match times | 116.1 | 2,570 | 19 |
| SpotBugs 4.10.5 + FindSecBugs 1.14.0 | all detectors, `-effort:max -low` (same effort/threshold as the Benchmark's own profile) | `spotbugs/all.xml.gz` (with `FindBugsProfile` per-component timing) | 85.9 | 21,243 | 78 patterns |
| PMD 7.30.0 | all 8 Java categories | `pmd/all.xml.gz`, `pmd/benchmark.txt.gz` (per-rule timing, `--benchmark`) | 139.1 | 148,810 | — |
| CodeQL 2.27.6 | `java-security-extended.qls` (124 queries) | `codeql/all.sarif.gz`; database build timed separately (`time_database.json`, 80.3 s) | 105.6 (analysis) | 4,695 | 19 |

`time_all.json` in each folder: wall/user/sys time and peak memory from `/usr/bin/time`.
`run_info.txt`: versions. These single full runs are for building the instance; costs used in the
model come from the repeated timing runs of phase 2 (PROJECT_SPEC §3.1).

### Observations from phase 1 (to use in the paper)
- Semgrep: 18 of the 19 firing rules carry CWE metadata; their CWEs cover the Benchmark categories.
  Fixed cost is visible in the timing output (config loading ≈ 14 s of 116 s).
- SpotBugs: 66 of 78 firing patterns carry a `cweid`. Many are non-security (style, performance) and
  will be dropped by CWE matching.
- SpotBugs time is dominated by **shared analysis engines** (e.g. `TypeDataflowFactory`,
  FindSecBugs `TaintDataflowEngine`) used by many detectors, not by the detectors themselves. The
  additive cost model is therefore an approximation for SpotBugs; experiment E7 measures its error.
- PMD: the official scorecard reader (BenchmarkUtils `PMDReader`) maps no PMD rule to a Benchmark CWE,
  so PMD scores 0 and contributes no candidate.

## Official scorecard check (`results/official_scorecard/`, `make check`)
Our CWE matching (`src/data/cwe.py`, replicating BenchmarkUtils @ `95344dd`) was compared with the
official BenchmarkUtils scorecard on the three full runs, **test case by test case: 0 of 2,740 cases
differ for every tool**. Scores (category-averaged TPR / FPR / TPR−FPR):
Semgrep .881 / .441 / .440, SpotBugs+FindSecBugs .972 / .534 / .438, CodeQL 1.000 / .380 / .620.

## Cost measurements (`data/raw/costs/`, `make costs`)
`<tool>_runs.csv`: one row per timed run (kind = empty / solo / subset / full, plus CodeQL `database`),
seeded random order, one discarded warm-up, single-threaded. `<tool>_findings.csv.gz`: the parsed
findings of every run (`run_id`), used for the detection model below.

| Tool | Runs | Empty (s) | Solo median (s) | All candidates (s) |
|---|---|---|---|---|
| Semgrep | 93 | 2.7 | 8.2 | 52.2 |
| SpotBugs | 102 | 3.8 | 17.8 | 23.0 |
| CodeQL | 95 | 9.0 (+ 79.6 database) | 41.8 | 63.0 (+ database) |

Scan time is **not additive**: SpotBugs with all 18 candidate detectors takes 23 s although single
detectors take up to 20 s each — the taint engine is shared. Held-out error (10 random subsets per
tool, MAPE) of the cost models: additive-from-solo M0 42 % / 287 % / 130 % (Semgrep / SpotBugs /
CodeQL); fitted M1 22 % / 9.8 % / 0.7 %; fitted with engine groups M2 21.5 % / 7.8 % / 0.8 %.
The instance uses the best per tool (M2, M2, M1).

## Detection model (phase 2 finding)
Detections are additive for Semgrep and CodeQL (every measured configuration reports exactly the
union of its rules' solo findings) but **not for SpotBugs**:
- `XssServletDetector` reports 944 test cases alone but 883 when any other taint detector is enabled;
- `TDesUsageDetector` reports only when `PotentialValueTracker` is enabled (a prerequisite);
- `TRUST_BOUNDARY_VIOLATION` is reported by two detectors (attributed per test case via solo runs).
The instance therefore takes `fires(r)` from the run with all candidates (attribution of bug patterns
from solo runs) and adds the measured prerequisite as a constraint `x_TDes ≤ x_PVT`. Checked on all
43 measured multi-unit configurations per tool (`data/processed/detection_check.csv`, E7c): the
predicted score equals the measured one exactly for every configuration; the naive "union of solo
runs" model is off by up to 0.050 for SpotBugs.

## Processed instance (`data/processed/`, `make data`)
`instance.json`: 46 rules (Semgrep 15, SpotBugs 17, CodeQL 14), 6 engine groups, 3 tools, 2,740 cases.
`units.csv` (TP/FP per unit), `cost_models.csv`, `cost_predictions.csv`, `detection_check.csv`.
