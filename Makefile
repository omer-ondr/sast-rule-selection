# Run inside the Docker containers:
#   docker compose run --rm app make all     # data -> tests -> experiments -> figures, tables, graphical abstract
#   docker compose run --rm tex make paper   # paper/main.pdf (TeX lives in its own image, docker/Dockerfile.tex)
SHELL := /bin/bash
PY    := python

.PHONY: all tools costs data test check experiments e7-runs figures paper env lock clean-results

all: data test experiments figures

## Run every SAST tool on the Benchmark (slow; outputs cached in data/raw/)
tools:
	bash scripts/run_tools/run_all.sh

## Measure scan-time costs of rule configurations (slow, about 3 h; outputs in data/raw/costs/)
costs:
	bash scripts/run_tools/measure_all.sh

## Build data/processed/instance.json from data/raw/
data:
	@test -d data/raw/semgrep || { echo "data/raw is empty: run 'make tools' first"; exit 1; }
	$(PY) -m src.data.build_instance

test:
	$(PY) -m pytest -q tests

## E1-E9. E7(b) runs the tools again (about 1 h): its output results/e7b_real_runs.csv is a timing
## measurement like data/raw/costs/, so it is kept and only re-measured by `make e7-runs`.
experiments: env
	$(PY) -m src.experiments.e1_main
	$(PY) -m src.experiments.e2_pareto
	$(PY) -m src.experiments.e3_budget
	$(PY) -m src.experiments.e4_generalization
	$(PY) -m src.experiments.e5_scalability
	$(PY) -m src.experiments.e6_per_category
	$(PY) -m src.experiments.e7_cost_validation --skip-runs
	$(PY) -m src.experiments.e8_model_ablation
	$(PY) -m src.experiments.e9_structure

check:
	bash scripts/check/official_scorecard.sh
	$(PY) scripts/check/compare_scorecard.py

e7-runs:
	$(PY) -m src.experiments.e7_cost_validation

## Figures, LaTeX tables and number macros of the paper, graphical abstract: all from results/*.csv
figures:
	$(PY) -m src.plots.figures
	$(PY) -m src.plots.tables
	$(PY) -m src.plots.graphical_abstract

## Compile the paper (run in the `tex` service)
paper:
	cd paper && latexmk -pdf -interaction=nonstopmode -halt-on-error main.tex

env:
	$(PY) -m src.env_info > results/env.json

## Regenerate pinned requirements.txt from requirements.in (inside the container)
lock:
	pip install -q -r requirements.in && pip freeze --exclude-editable | sort > requirements.txt

clean-results:
	rm -rf results/*.csv paper/figures/*.pdf paper/generated
