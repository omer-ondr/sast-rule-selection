# Budget-Constrained Rule Selection for Multi-Tool SAST via Integer Programming

Term project for *Optimization Theory and Application*. Which rules of several static application
security testing (SAST) tools should be enabled to maximize the OWASP Benchmark score under a
scan-time budget? We model this as a mixed-integer linear program and compare it with greedy and
local-search heuristics, an LP bound and non-optimized baselines. See `PROJECT_SPEC.md` for the full design.

## Requirements
Only **Docker** (Docker Desktop on Windows/macOS, or Docker Engine on Linux) and git.
Every tool (JDK, Maven, Semgrep, SpotBugs + FindSecBugs, PMD, CodeQL, Python 3.11, solvers) is pinned
inside the image (`docker/Dockerfile`); LaTeX is in a second image (`docker/Dockerfile.tex`).

## Reproduce
```bash
docker compose build                      # once; downloads and builds everything
docker compose run --rm app make all      # data -> tests -> experiments -> figures/tables
docker compose run --rm tex make paper    # paper/main.pdf
```
Raw tool outputs are stored in `data/raw/`, so `make all` does not re-run the SAST tools.
To re-run them from scratch (slow):
```bash
docker compose run --rm app make tools
```
The container is limited to 4 CPUs and 8 GB RAM (`docker-compose.yml`) so that scan-time
measurements are comparable between runs.

## Layout
| Path | Content |
|---|---|
| `scripts/run_tools/` | Run each SAST tool on the Benchmark |
| `src/data/` | Parsing, CWE matching, cost measurement, instance building |
| `src/models/` | MILP, greedy, local search, LP relaxation, baselines |
| `src/experiments/` | E1–E9, each writes `results/*.csv` |
| `src/plots/` | Figures, LaTeX tables and number macros from `results/*.csv` (`paper/figures/`, `paper/generated/`) |
| `paper/` | IEEE paper (`main.tex`, `main.pdf`) and graphical abstract (`graphical_abstract.pdf/.png`) |
| `scripts/check/` | Official BenchmarkUtils scorecard check (`make check`) |

Every number in the paper comes from a `\newcommand` in `paper/generated/numbers.tex`, written by
`src/plots/tables.py` from the result files; none is typed by hand.

Runtime of `make all`: about 15 minutes with the committed results (E2 solves the ε-constraint once per
Pareto point). E5 (synthetic scalability, 300 s MILP limit) resumes from `results/e5_scalability.csv`;
delete that file to recompute it (about 5 h).
The timing measurements (`make costs`, about 3 h; `make e7-runs`, about 1 h) are kept in the repository
and only re-run on request; run them on an idle machine.
