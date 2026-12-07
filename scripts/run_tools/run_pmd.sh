#!/usr/bin/env bash
# PMD: every Java rule category, single thread, no cache, with per-rule benchmark report.
source "$(dirname "$0")/common.sh"
OUT="$SCRATCH/pmd"; DEST="$RAW/pmd"; mkdir -p "$OUT" "$DEST"
CATS=bestpractices,codestyle,design,documentation,errorprone,multithreading,performance,security
RULESETS=$(echo "$CATS" | sed 's#\([a-z]*\)#category/java/\1.xml#g')

cd "$BENCH"
# PMD exits with 4 when it finds violations: that is not an error here.
timed "$OUT/time_all.json" \
  bash -c 'pmd check -d "$0" -R "$1" -f xml -r "$2" --no-cache --no-progress -t 0 --benchmark \
             --no-fail-on-violation 2> "$3"' \
    "$SRC" "$RULESETS" "$OUT/all.xml" "$OUT/benchmark.txt"
log "pmd: done ($(grep -c '<violation' "$OUT/all.xml") findings)"
for f in "$OUT"/*; do case "$f" in *time_*.json) cp "$f" "$DEST"/ ;; *) gzip -9 -c "$f" > "$DEST/$(basename "$f").gz" ;; esac; done
