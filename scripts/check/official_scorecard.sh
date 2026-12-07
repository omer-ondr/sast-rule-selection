#!/usr/bin/env bash
# Score our full tool runs with the official OWASP BenchmarkUtils scorecard (sanity check of src/data matching).
# Output: results/official_scorecard/ (the generated scorecard files we need)
set -euo pipefail
W=$(mktemp -d)
cp -r /opt/BenchmarkJava "$W/bj"
cd "$W/bj"
rm -rf results/* scorecard
zcat /work/data/raw/semgrep/all.json.gz  > results/Benchmark_1.2-semgrep-v1.188.0.json
zcat /work/data/raw/spotbugs/all.xml.gz  > results/Benchmark_1.2-findsecbugs-v1.14.0.xml
zcat /work/data/raw/codeql/all.sarif.gz  > results/Benchmark_1.2-codeql-v2.27.6.sarif
MAVEN_OPTS="-Xmx6G" mvn -o -B -q -Djava.awt.headless=true org.owasp:benchmarkutils-maven-plugin:create-scorecard >/dev/null
mkdir -p /work/results/official_scorecard
cp scorecard/*.csv /work/results/official_scorecard/ 2>/dev/null || true
cp scorecard/Benchmark_v1.2_Scorecard.html /work/results/official_scorecard/ 2>/dev/null || true
ls scorecard | grep -v -E "png$" | head -50
