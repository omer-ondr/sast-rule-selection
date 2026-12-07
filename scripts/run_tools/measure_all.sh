#!/usr/bin/env bash
# Cost measurement for every tool (slow: about 3 hours). Run inside the container.
set -euo pipefail
for t in semgrep spotbugs codeql; do
  python -m src.data.measure_costs --tool "$t"
done
