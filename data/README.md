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
- PMD rules have no CWE metadata; mapping is manual (`data/cwe_map.csv`, phase 2).

## Processed instance (`data/processed/`)
Phase 2: `instance.json` (see PROJECT_SPEC §3).
