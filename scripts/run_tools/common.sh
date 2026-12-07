#!/usr/bin/env bash
# Shared settings for the SAST tool runs. Sourced by the run_*.sh scripts.
# All tools run single-threaded so that measured times are comparable and additive.
set -euo pipefail

BENCH="${BENCHMARK_DIR:-/opt/BenchmarkJava}"
SRC="src/main/java"            # relative to $BENCH (Semgrep, PMD)
CLASSES="target/classes"       # relative to $BENCH (SpotBugs)
RAW="${RAW_DIR:-/work/data/raw}"
# Tools write into the container's own filesystem first: writing straight to the bind-mounted
# host folder (/work on Windows) is very slow and would distort the measured scan times.
SCRATCH="$(mktemp -d)"

# Record wall-clock time, CPU time and peak memory of a command into $1.
timed() {
  local out="$1"; shift
  /usr/bin/time -f '{"wall_sec": %e, "user_sec": %U, "sys_sec": %S, "max_rss_kb": %M, "exit": %x}' \
    -o "$out" "$@"
}

log() { echo "[$(date +%H:%M:%S)] $*" >&2; }
