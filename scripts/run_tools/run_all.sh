#!/usr/bin/env bash
# Run every SAST tool once on the OWASP Benchmark (full rule sets) and record versions.
source "$(dirname "$0")/common.sh"
D="$(dirname "$0")"
mkdir -p "$RAW"
{
  echo "date_utc: $(date -u +%FT%TZ)"
  echo "versions: ${TOOL_VERSIONS:-unknown}"
  echo "nproc_visible: $(nproc)"
} > "$RAW/run_info.txt"
bash "$D/run_semgrep.sh"
bash "$D/run_spotbugs.sh"
bash "$D/run_pmd.sh"
bash "$D/run_codeql.sh"
log "all tools done"
