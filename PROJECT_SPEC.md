# PROJECT_SPEC — Budget-Constrained SAST Rule Selection

> Single source of truth for this project. Claude Code: read this file before every task.
> Every number, table and figure in the paper must be produced by a script in this repo.
> Do not hand-edit results.

## 0. Deliverables and grading goals (deadline: 8 days)
1. IEEE-format paper (LaTeX, `IEEEtran` conference class), **≤ 10 pages**
2. Code repo (GitHub) that reproduces every result with one command (see §1)
3. Graphical abstract (single image, PNG + PDF)

Working title: *Budget-Constrained Rule Selection for Multi-Tool Static Application Security Testing via Integer Programming*

The course grades four abilities. Each one must be clearly visible in the paper:

| Ability | Where it is shown |
|---|---|
| Model the problem | §4 formulation, problem class, proof that y/z can be relaxed, per-CWE decomposition |
| Choose a method that fits the structure | §4 structural analysis (submodularity, difference of submodular, fixed charges) → §5 method choice |
| Implement it | Clean repo, unit tests, one-command reproduction in Docker |
| Judge the result critically | Generalization test (E4), timing-model validation (E7), strong heuristic baseline (B4), honest limitations |

## 1. Environment (Docker-first)
Host: Windows 11 + Docker Desktop (WSL2 backend). **All work runs inside Docker**. Do not install the
tools or Python packages on the host (the host Python is 3.14 and is not used).

- `docker/Dockerfile`: Ubuntu LTS base, pinned versions of: Python 3.11 + `requirements.txt`,
  JDK (version compatible with OWASP Benchmark build), Maven, Semgrep, SpotBugs + FindSecBugs plugin,
  PMD, TeX Live (enough for `IEEEtran` + `latexmk`), GNU make.
- One image for everything. Optionally a separate slimmer `paper` stage if TeX makes the image too large.
- Entry points (work the same on any OS with Docker):
  - `docker compose build`
  - `docker compose run --rm app make all` → data → solve → experiments → figures → paper PDF
  - `docker compose run --rm app make test`
- The repo is bind-mounted into the container, so outputs land in the host folder.
- Tool runs (Day-1 work) are cached: `make data` reuses `data/raw/` if present, so `make all` on a fresh
  clone does not have to re-run the SAST tools unless `make tools` is called. Raw SARIF/XML outputs are
  committed (or released as an archive if too large).
- `results/env.json` records: CPU, RAM, OS/kernel, Docker image digest, Python, solver and tool versions.
- Note on timing: tool scan times are measured inside the same container on the same machine; record
  the Docker resource limits (CPUs, memory) used.
- Git from the start; push to GitHub. Line endings: `.gitattributes` with `* text=auto eol=lf`
  (shell scripts must stay LF on Windows).

## 2. Problem
Organizations run several SAST tools together, which gives thousands of rules. Turning everything on
gives more true positives (TP), but it also gives many false positives (FP) and long scan times.
**Question:** which subset of rules (and therefore tools) should be enabled to maximize detection
quality under a scan-time budget?

## 3. Data
- **OWASP Benchmark for Java v1.2**: about 2,740 test cases across 11 CWE categories. Each test case has
  a ground-truth label in `expectedresults-1.2.csv`. Verify version and counts at setup time and record
  them in `data/README.md`. Build it with Maven inside the container (SpotBugs needs bytecode).
- **Tools** (run once on the Benchmark; save raw output, SARIF where possible):
  - Semgrep (Java security rulesets; `--time` for per-rule timing)
  - SpotBugs + FindSecBugs
  - PMD (security-relevant rules)
  - Optional, only if time allows: CodeQL (`java-security-extended`). Check license terms first.
- **Decision units ("rules")**: the unit must be something whose cost can actually be saved.
  - Semgrep: one rule.
  - PMD: one rule.
  - SpotBugs/FindSecBugs: one **detector** (a detector may emit several bug patterns; disabling a single
    pattern saves no time). Its findings are the union of its patterns' findings.
    Each pattern keeps its own CWE for matching.
- **Default rulesets** (needed for baselines B2/B3), fixed and documented in `data/README.md`:
  - Semgrep: a named registry config (e.g. `p/java`), pinned by downloading the rules into the repo
  - SpotBugs: default detectors **without** FindSecBugs; SpotBugs+FindSecBugs reported separately
  - PMD: the `category/java/security.xml` category (plus any security-relevant rules we add, listed)
- **Matching** (same as the official Benchmark scorecard): a finding counts on test case *i* if it is
  reported in test case *i*'s file **and** its rule's CWE matches test case *i*'s CWE category.
  Mapping table `data/cwe_map.csv` (rule → CWE). Rules with no CWE mapping are dropped; log how many.
- **Pruning:** rules that fire on no test case are removed. Report counts before and after pruning.
- **Sanity check:** compute each tool's Benchmark score with our pipeline and compare with the score
  produced by OWASP's official scorecard generator (BenchmarkUtils) on the same raw output. Differences
  must be explained in `data/README.md`.

### 3.1 Cost measurement
Cost = scan time in seconds. Each measurement is repeated **k = 5** times; use the median and keep the
spread (reported in the paper).
- Fixed cost `F_t`: tool run with a trivial/no-op rule set (startup, parsing, class loading).
- Per-rule cost `c_r`:
  - Semgrep: from `--time` output (per-rule match times).
  - PMD: per-rule timing report of the pinned version if available; otherwise run each rule alone and
    subtract `F_t`.
  - SpotBugs: run each detector alone (`-visitors`) and subtract `F_t`.
- Negative or near-zero differences are clipped to a small floor; log how many.
- The additive model `F_t + Σ c_r` is an **assumption**; it is tested in E7.

Output of the data stage: `data/processed/instance.json` with
`rules[r] = {tool, cwe, cost_sec}`, `tools[t] = {fixed_cost_sec}`, `cases[i] = {cwe, label}`,
`fires[r] = [case ids]`, plus metadata (versions, counts, dropped/pruned numbers).

## 4. Formulation (MILP)
Sets: rules R, tools T, CWE categories C; positive cases P = ∪ P_c, negative cases N = ∪ N_c.
R(i) = rules that fire on case i. t(r) = tool owning rule r.

Variables: `x_r ∈ {0,1}` (rule on), `u_t ∈ {0,1}` (tool run), `y_i ∈ [0,1]` (i ∈ P detected),
`z_j ∈ [0,1]` (j ∈ N flagged).

```
max   (1/|C|) Σ_{c∈C} [ (1/|P_c|) Σ_{i∈P_c} y_i  −  λ (1/|N_c|) Σ_{j∈N_c} z_j ]
s.t.  y_i ≤ Σ_{r∈R(i)} x_r                 ∀ i∈P              # coverage
      z_j ≥ x_r                            ∀ j∈N, r∈R(j)       # any enabled rule firing on a negative = FP
      x_r ≤ u_{t(r)}                       ∀ r                 # rule needs its tool (disaggregated form)
      Σ_t F_t u_t + Σ_r c_r x_r ≤ B                            # scan-time budget
      x, u binary
```
- With λ = 1 the objective is **exactly the official OWASP Benchmark score** (mean over categories of
  TPR_c − FPR_c). A pooled (micro) variant with weights 1/|P|, 1/|N| is reported as a secondary result.
- y and z may be continuous: for fixed binary x, the optimum sets y_i = min(1, Σ x_r) and
  (for λ > 0) z_j = max_{r∈R(j)} x_r, both integral. Prove this in the paper. For λ = 0, z is irrelevant.
- `x_r ≤ u_t` per rule (not the aggregated `Σ x_r ≤ M u_t`) gives a tighter LP relaxation; state why.

Class: mixed-integer linear program. The core is **budgeted maximum coverage** with fixed charges,
which is NP-hard.

Structure to discuss in the paper:
- λ = 0, no fixed costs: objective is monotone submodular → cost-benefit greedy + best singleton gives a
  (1−1/e)/2 guarantee, partial enumeration gives (1−1/e) (Khuller, Moss & Naor 1999).
- λ > 0: TP coverage minus FP coverage is a **difference of submodular functions**, non-monotone; the
  greedy guarantee is lost. This motivates the exact MILP.
- Fixed charges break the guarantee even for λ = 0 (the first rule of a tool carries all of F_t).
- **Decomposition:** a rule only affects cases of its own CWE, so the problem separates by category
  except for the budget and the shared tool fixed costs. Discuss this; it explains why the real instance
  may be easy for the MILP, and why the synthetic scaling study (E5) is needed.
  Optional: Lagrangian relaxation of the budget constraint as a further bound.

## 5. Methods
1. **Exact MILP**: HiGHS (`highspy`), with OR-Tools CP-SAT as a cross-check on small instances.
   Record runtime, optimality gap, node count.
2. **Cost-benefit greedy**: add the rule with the best marginal objective gain per unit cost (cost
   includes F_t if its tool is off) until no positive-gain rule fits. Variants:
   - best-singleton variant (for the guarantee),
   - **tool-bundle** candidates (tool + its best k rules as one move), to address the fixed-charge issue.
3. **LP relaxation**: upper bound; used to report the greedy gap on large instances where the MILP times
   out. Optional: randomized rounding.

Baselines (no optimization):
- B1: all rules of all tools
- B2: each tool alone, with its default ruleset
- B3: union of the default rulesets
- **B4 (strong heuristic):** keep each rule whose own (TPR contribution − λ·FPR contribution) > 0, then
  drop the lowest gain/cost rules until the budget fits. The MILP must be shown to beat a sensible
  heuristic, not only trivial baselines.

## 6. Experiments
- **E1 Main result:** λ = 1, B = cost of B1, then B at 25/50/75%. Table: TPR, FPR, score, #rules,
  #tools, predicted cost, solve time for MILP, greedy variants and B1–B4.
- **E2 Pareto front:** **ε-constraint** method (max TPR s.t. FPR ≤ ε, sweep ε) gives the true front;
  also mark the weighted-sum (λ ∈ [0, 3]) points, which only find supported (convex-hull) points. Greedy
  points on the same plot.
- **E3 Budget sweep:** objective vs B for MILP, greedy and the LP bound.
- **E4 Generalization (key for critical evaluation):** stratified 50/50 split by CWE; select on train,
  evaluate on test; 10 seeds; mean ± std. Compare against B1–B4 on the same splits. Discuss overfitting
  to the synthetic Benchmark.
- **E5 Scalability:** synthetic instances matching the real one's statistics (fire-rate distribution,
  TP/FP ratio per rule, costs, number of tools and categories), |R| ∈ {100, 500, 1k, 5k, 10k}, 5 instances
  each. MILP time and gap (300 s limit) vs greedy time and gap to LP bound.
- **E6 Per-CWE breakdown** of the selected rules (which tools win which categories).
- **E7 Timing-model validation:** actually run the selected configurations from E1 (and B1) in the
  container, measure wall time (k = 5), compare with the predicted `Σ F_t u_t + Σ c_r x_r`. Report
  relative error. This turns the additive-cost assumption into a measured result.

All random seeds fixed. Hardware/software recorded in `results/env.json`.

## 7. Repo layout
```
README.md            # setup (Docker) + one-command reproduction
PROJECT_SPEC.md
Makefile             # tools → data → solve → experiments → figures → paper
docker/Dockerfile
docker-compose.yml
requirements.txt     # pinned versions
.gitattributes
scripts/run_tools/   # shell scripts to run each SAST tool on the Benchmark (and timing runs)
src/data/            # SARIF/XML parsing, CWE matching, cost measurement, instance building
src/models/          # milp.py, greedy.py, lp_relax.py, baselines.py
src/experiments/     # e1..e7, each writes results/*.csv
src/plots/           # each figure from results/*.csv → paper/figures/*.pdf
tests/               # pytest
data/raw/ data/processed/
results/
paper/               # main.tex (IEEEtran), refs.bib, figures/
graphical_abstract/
```
Tests: instance builder (on a tiny hand-made SARIF fixture), the score computation (against a
hand-computed example), the "greedy ≤ MILP ≤ LP bound" invariant on small random instances, and
MILP == brute force on tiny instances.

## 8. Paper outline (≤ 10 pages)
- Abstract (150–250 words) + Index Terms
- I Introduction: alert fatigue, multi-tool SAST cost; contributions (formulation that reproduces the
  official score, structural analysis, empirical study with generalization and timing validation)
- II Related Work: SAST benchmarking and tool combination; budgeted max coverage and submodular /
  DS optimization; test-suite minimization as a close analogue. **Every reference must be real and
  verified (DOI or official URL checked). No invented citations.**
- III Problem Formulation (§4)
- IV Method (§5 + why each one fits the structure)
- V Experimental Setup (data, tools and versions, matching, cost measurement, hardware, baselines)
- VI Results and Discussion (E1–E7)
- VII Conclusion and Limitations: synthetic benchmark vs real code, additive runtime assumption (and
  what E7 showed), CWE-matching rule, one language (Java), overfitting to the benchmark, timing noise

Quality checklist before submission: page limit, every figure readable in grayscale, every number in
the text traceable to a `results/*.csv`, all references verified, clean run from a fresh clone.

## 9. Graphical abstract
Left: several tools → thousands of rules. Middle: the MILP box (objective + budget).
Right: the selected subset plus the Pareto plot thumbnail and the headline numbers
(score gain, time saved). Generated by a script (matplotlib or TikZ), not drawn by hand.

## 10. Plan (phases; day numbers are only a rough guide, work can overlap)
| Phase | Work | Done when |
|---|---|---|
| 1 | Repo + git, Dockerfile, tool install, Benchmark build, run all tools, store raw output | raw outputs in `data/raw/`, versions pinned |
| 2 | Parsing, CWE matching, cost measurement, instance.json, sanity check vs official scorecard | per-tool scores match (or differences explained) |
| 3 | MILP, greedy variants, LP relaxation, baselines + tests | `make test` passes |
| 4 | E1–E4, E6 | CSVs in `results/` |
| 5 | E5, E7 + all figures and tables | figures in `paper/figures/` |
| 6 | Paper III–VI | draft |
| 7 | Paper I, II, VII, abstract; verify references | full draft ≤ 10 pages |
| 8 | Graphical abstract, page check, fresh-clone `make all` in Docker | submission ready |

**Fallback if tool setup slips:** drop PMD/CodeQL and continue with Semgrep + FindSecBugs only.
The method and experiments do not change.
