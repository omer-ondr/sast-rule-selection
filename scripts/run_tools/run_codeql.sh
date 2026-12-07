#!/usr/bin/env bash
# CodeQL: build the database (Maven build of the Benchmark, offline), then run the
# java-security-extended suite (same suite as the Benchmark's own runCodeQL.sh). Single thread.
source "$(dirname "$0")/common.sh"
OUT="$SCRATCH/codeql"; DEST="$RAW/codeql"; mkdir -p "$OUT" "$DEST"
DB="$SCRATCH/db"; SRCCOPY="$SCRATCH/bench-src"

# Build from a copy: `mvn compile` must not touch the classes the other tools analyse.
mkdir -p "$SRCCOPY" && (cd "$BENCH" && tar --exclude=./target -cf - .) | (cd "$SRCCOPY" && tar -xf -)
cd "$SRCCOPY"
timed "$OUT/time_database.json" \
  codeql database create "$DB" --language=java --overwrite --threads=1 --ram=6000 \
    --command="mvn -o -B -q compile -Dspotless.skip=true"
timed "$OUT/time_all.json" \
  codeql database analyze "$DB" codeql/java-queries:codeql-suites/java-security-extended.qls \
    --format=sarifv2.1.0 --output="$OUT/all.sarif" --threads=1 --ram=6000
log "codeql: done ($(jq '[.runs[].results[]] | length' "$OUT/all.sarif") findings)"
for f in "$OUT"/*; do case "$f" in *time_*.json) cp "$f" "$DEST"/ ;; *) gzip -9 -c "$f" > "$DEST/$(basename "$f").gz" ;; esac; done
