# Run inside the Docker container:  docker compose run --rm app make all
# Pipeline: tools -> data -> experiments -> figures -> paper
SHELL := /bin/bash
PY    := python

.PHONY: all tools data test experiments figures paper env lock clean-results

all: data test experiments figures paper

## Run every SAST tool on the Benchmark (slow; outputs cached in data/raw/)
tools:
	bash scripts/run_tools/run_all.sh

## Build data/processed/instance.json from data/raw/
data:
	@test -d data/raw/semgrep || { echo "data/raw is empty: run 'make tools' first"; exit 1; }
	$(PY) -m src.data.build_instance

test:
	$(PY) -m pytest -q tests

experiments: env
	@echo "TODO: experiments (phase 4-5)"

figures:
	@echo "TODO: figures (phase 5)"

paper:
	@echo "TODO: paper (phase 6)"

env:
	$(PY) -m src.env_info > results/env.json

## Regenerate pinned requirements.txt from requirements.in (inside the container)
lock:
	pip install -q -r requirements.in && pip freeze --exclude-editable | sort > requirements.txt

clean-results:
	rm -rf results/*.csv paper/figures/*.pdf
