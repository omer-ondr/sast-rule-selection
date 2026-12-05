# Budget-Constrained Rule Selection for Multi-Tool SAST via Integer Programming

Term project for *Optimization Theory and Application*. Which rules of several static application
security testing (SAST) tools should be enabled to maximize the OWASP Benchmark score under a
scan-time budget? We model this as a mixed-integer linear program and compare it with greedy
heuristics, an LP bound and non-optimized baselines. See `PROJECT_SPEC.md` for the full design.

## Requirements
Only **Docker** (Docker Desktop on Windows/macOS, or Docker Engine on Linux) and git.
Every tool (JDK, Maven, Semgrep, SpotBugs + FindSecBugs, PMD, Python 3.11, solvers, LaTeX) is pinned
inside the image (`docker/Dockerfile`).

## Reproduce
```bash
docker compose build                      # once; downloads and builds everything
docker compose run --rm app make all      # data -> tests -> experiments -> figures -> paper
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
| `src/models/` | MILP, greedy, LP relaxation, baselines |
| `src/experiments/` | E1–E7, each writes `results/*.csv` |
| `src/plots/` | Figures from `results/*.csv` into `paper/figures/` |
| `paper/` | IEEE paper (LaTeX) |
| `graphical_abstract/` | Graphical abstract |
