#!/usr/bin/env bash
# Semgrep: every Java rule of the pinned semgrep-rules commit, with per-rule timing (--time).
source "$(dirname "$0")/common.sh"
OUT="$SCRATCH/semgrep"; DEST="$RAW/semgrep"; mkdir -p "$OUT" "$DEST"
RULES="${SEMGREP_RULES_DIR:-/opt/semgrep-rules}/java"

log "semgrep: $(find "$RULES" -name '*.yaml' -o -name '*.yml' | wc -l) rule files"
cd "$BENCH"
timed "$OUT/time_all.json" \
  semgrep scan --config "$RULES" --metrics=off --disable-version-check --no-git-ignore \
    --jobs 1 --time --quiet \
    --json-output="$OUT/all.json" --sarif-output="$OUT/all.sarif" \
    "$SRC" > /dev/null
log "semgrep: done ($(jq '.results | length' "$OUT/all.json") findings)"
for f in "$OUT"/*; do case "$f" in *time_*.json) cp "$f" "$DEST"/ ;; *) gzip -9 -c "$f" > "$DEST/$(basename "$f").gz" ;; esac; done
