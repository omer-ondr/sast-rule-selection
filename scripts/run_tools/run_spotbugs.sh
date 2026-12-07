#!/usr/bin/env bash
# SpotBugs + FindSecBugs: all detectors, effort max, all confidence levels
# (same effort/threshold as the Benchmark's own findsecbugs profile, but without its include filter).
source "$(dirname "$0")/common.sh"
OUT="$SCRATCH/spotbugs"; DEST="$RAW/spotbugs"; mkdir -p "$OUT" "$DEST"
CP_FILE="$(mktemp)"; tr ':' '\n' < "$BENCH/classpath.txt" > "$CP_FILE"

cd "$BENCH"
timed "$OUT/time_all.json" \
  spotbugs -textui -effort:max -low -maxHeap 4096 \
    -pluginList "$SPOTBUGS_HOME/findsecbugs-plugin.jar" \
    -auxclasspathFromFile "$CP_FILE" \
    -xml:withMessages="$OUT/all.xml" \
    "$CLASSES"
log "spotbugs: done ($(grep -c '<BugInstance' "$OUT/all.xml") findings)"
for f in "$OUT"/*; do case "$f" in *time_*.json) cp "$f" "$DEST"/ ;; *) gzip -9 -c "$f" > "$DEST/$(basename "$f").gz" ;; esac; done
