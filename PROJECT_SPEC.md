# PROJECT_SPEC — Budget-Constrained SAST Rule Selection

> Single source of truth for this project. Claude Code: read this file before every task.
> Every number, table and figure in the paper must be produced by a script in this repo.
> Do not hand-edit results.

## 0. Deliverables and grading goals (deadline: 8 days)
1. IEEE-format paper (LaTeX, `IEEEtran` conference class), **≤ 10 pages; target 7–8 pages** (the instructor prefers that length)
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
- **Tools** (each run once with its full rule set on the Benchmark; raw output in `data/raw/`):
  - Semgrep 1.188.0, all Java rules of `semgrep-rules`
  - SpotBugs 4.10.5 + FindSecBugs 1.14.0, all detectors, `-effort:max -low`
  - CodeQL 2.27.6, `java-security-extended` suite (same suite as the Benchmark's own `runCodeQL.sh`).
    License: CodeQL CLI terms allow academic research on open-source code; the Benchmark is open source.
  - PMD 7.30.0, all Java categories. **Result:** the official PMDReader maps no PMD rule to any Benchmark
    CWE, so PMD scores 0 and has no candidate unit. It stays in the paper as a baseline (B2) and as an
    example of a tool the optimizer correctly never runs.
- **Decision units ("rules")**: the unit must be something whose cost can actually be saved.
  - Semgrep: one rule. CodeQL: one query.
  - SpotBugs/FindSecBugs: one **detector** (a detector may emit several bug patterns; disabling a single
    pattern saves no time). What a detector really reports is taken from its **solo run** (§3.1), not
    guessed from plugin metadata (several patterns are declared by more than one detector; e.g. all
    `XSS_SERVLET` findings come from `XssServletDetector`, none from `XssJspDetector`).
- **Default rulesets** (baselines B2/B3), documented in `data/README.md`:
  - Semgrep: `p/security-audit` (the config used by the Benchmark's `runSemgrep.sh`); store only the
    rule ids of the pack, mapped onto the pinned local rules
  - SpotBugs: default detectors without FindSecBugs; SpotBugs+FindSecBugs reported separately
  - CodeQL: the `java-security-extended` suite
  - PMD: `category/java/security.xml`
- **Matching** = the official scorecard, replicated from BenchmarkUtils source (`src/data/cwe.py`,
  file and class cited there): a finding counts on test case *i* if it is in *i*'s file and its CWE
  (after the reader's translation, e.g. Semgrep 326→327, 338→330; SpotBugs SECURITY category only,
  23/36→22; CodeQL first CWE tag, 94→78, 335→330, and 327 accepted for 328) equals *i*'s CWE.
- **Candidates / pruning:** a unit is a candidate if in the full run it has ≥ 1 matching finding
  (TP or FP). Phase 2 counts: Semgrep 15 of 126 rule files, SpotBugs 18 detectors (from 78 firing
  patterns), CodeQL 14 of 18 firing queries, PMD 0.
- **Sanity check:** compute each tool's Benchmark score with our pipeline and compare with the score
  produced by OWASP's official scorecard generator (BenchmarkUtils) on the same raw output. Differences
  must be explained in `data/README.md`.

### 3.1 Cost measurement and cost model
Cost = wall-clock scan time in seconds, single-threaded, inside the container.
**Finding (phase 2): times are strongly non-additive.** Rules share analysis engines. Example (CodeQL):
empty run 9 s, `sql-injection` alone 44 s, `insecure-cookie` alone 45 s, all 124 queries 106 s. An
additive model built from solo runs would overestimate a full configuration several times.

Measurement design (`src/data/measure_costs.py`), per tool, one random seeded order after a discarded
warm-up run: empty runs (k=5), solo run of every candidate (k=3), **40 random subsets** of the
candidates (30 train / 10 test), full candidate set (k=3); CodeQL database creation (k=5). Every run's
findings are stored (this also tests that findings of a configuration = union of its units' findings).

Cost model, fitted on the train runs by non-negative least squares:
```
T_t(S) = a_t + Σ_g b_g · [S ∩ g ≠ ∅] + Σ_{r∈S} c_r          (S ≠ ∅)
```
a_t = tool start-up (+ CodeQL database), g = **engine groups** inside a tool (data-flow/taint engine vs.
syntactic rules), b_g = one-off cost of starting engine g, c_r = rule's own cost. Groups come from the
tools themselves: Semgrep `mode: taint`; CodeQL `@kind path-problem`; SpotBugs detectors whose solo
profile shows the FindSecBugs `TaintDataflowEngine`. Compared models (E7, on the held-out test runs):
M0 additive from solo runs, M1 regression without groups, M2 regression with groups.
The best model by test error defines the instance costs.

Output of the data stage: `data/processed/instance.json` with
`rules[r] = {tool, group, cost_sec}`, `groups[g] = {tool, cost_sec}`, `tools[t] = {fixed_cost_sec}`,
`cases[i] = {category, real}`, `fires[r] = [case ids]`, plus metadata (versions, counts, model errors).

## 4. Formulation (MILP)
Sets: rules R, tools T, CWE categories C; positive cases P = ∪ P_c, negative cases N = ∪ N_c.
R(i) = rules that fire on case i. t(r) = tool owning rule r.

Variables: `x_r ∈ {0,1}` (rule on), `w_g ∈ {0,1}` (engine group g started), `u_t ∈ {0,1}` (tool run),
`y_i ∈ [0,1]` (i ∈ P detected), `z_j ∈ [0,1]` (j ∈ N flagged). g(r) = engine group of rule r.

```
max   (1/|C|) Σ_{c∈C} [ (1/|P_c|) Σ_{i∈P_c} y_i  −  λ (1/|N_c|) Σ_{j∈N_c} z_j ]
s.t.  y_i ≤ Σ_{r∈R(i)} x_r                 ∀ i∈P              # coverage
      z_j ≥ x_r                            ∀ j∈N, r∈R(j)       # any enabled rule firing on a negative = FP
      x_r ≤ w_{g(r)}                       ∀ r                 # rule needs its engine
      w_g ≤ u_{t(g)}                       ∀ g                 # engine needs its tool
      x_r ≤ x_q                            ∀ q ∈ req(r)        # measured prerequisite (SpotBugs)
      Σ_t a_t u_t + Σ_g b_g w_g + Σ_r c_r x_r ≤ B              # scan-time budget (fitted cost model §3.1)
      x, w, u binary
```
A **two-level fixed-charge** (hierarchical) budgeted coverage problem: tool → engine → rule.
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
- Fixed charges break the guarantee even for λ = 0 (the first rule of a tool carries all of a_t, the
  first rule of an engine all of b_g). The cost function S ↦ T(S) is itself submodular (shared engines),
  so the budget constraint is a *submodular knapsack*; the hierarchy keeps it linear in (x, w, u).
- Phase-2 observation for the motivation: all tools together score 0.363, worse than CodeQL alone
  (0.620), Semgrep alone (0.440) or SpotBugs+FindSecBugs alone (0.437); single queries such as CodeQL
  `java/concatenated-sql-query` (0 TP, 120 FP) only add false positives.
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
4. **Local search** (added after review): best-improvement add/drop moves (add a rule with its
   prerequisites, drop a rule with its dependents), from the empty set and from the greedy solution, best
   of both. Also used as a warm start for the MILP in E5.

Ties in the MILP are broken lexicographically: stage 1 maximizes the score, stage 2 minimizes the scan
time (then the number of rules; for the ε-constraint, the FPR) at that score. A small cost term in the
objective is not provably harmless and failed numerically in a test.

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
- **E2 Pareto front:** **ε-constraint** method (max TPR s.t. FPR ≤ ε; ε set just below the FPR of
  each solution until ε < 0, ε-row scaled by 1e3 against HiGHS's 1e-6 row tolerance) gives the true front;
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
- **E9 Instance structure:** rules that span categories, exact optimum by enumeration over tool subsets
  and per-category rule subsets, local search from each start. Shows why the real instance is easy.
- **E7 Cost-model validation:** (a) prediction error (MAPE, max error) of M0/M1/M2 on the held-out
  random-subset runs of §3.1; (b) actually run the configurations selected in E1 (and B1–B4) in the
  container (k = 3) and compare real time with the predicted cost; (c) detection model: for every
  measured configuration, the score predicted from fires() (full-run attribution + prerequisites)
  vs the score of the findings that run really produced, and the naive "union of solo runs" model
  for comparison (it fails for SpotBugs, see data/README.md). This turns both modelling assumptions
  into measured results.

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

## 8. Paper outline (target 7–8 pages, hard limit 10)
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
| 7 | Paper I, II, VII, abstract; verify references | full draft, 7–8 pages |
| 8 | Graphical abstract, page check, fresh-clone `make all` in Docker | submission ready |

Status (2026-12-09): all phases done. Revision after an independent review (REVISION_TASKS.md): local
search added (it reaches the optimum on the real instance, which is small, nearly separable by category
and not budget-bound at the full budget; it falls behind when the budget binds), lexicographic tie-break,
exact iterative ε-constraint, E9 structure checks, E5 with local search and a MILP started from it,
related work extended. Figures, tables, number macros and the graphical abstract are generated from
results/.