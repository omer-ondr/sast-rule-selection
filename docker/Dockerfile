# One image for the whole pipeline: SAST tools, OWASP Benchmark, Python solvers.
# All versions are pinned here; they are also written to results/env.json at run time.
#
# The build network may be unreliable, so every download step:
#   - is retried (docker/retry.sh),
#   - keeps what it already downloaded in a BuildKit cache mount, so a failed build
#     resumes instead of starting over (apt, pip, Maven, plain downloads).
FROM python:3.11-slim-bookworm

ARG MAVEN_VERSION=3.9.11
ARG SPOTBUGS_VERSION=4.10.5
ARG FINDSECBUGS_VERSION=1.14.0
ARG PMD_VERSION=7.30.0
ARG SEMGREP_VERSION=1.188.0
# Git commits (fetched 2026-12-05)
ARG BENCHMARK_COMMIT=cf1a3e951c25e07dee587d5d6f5474f22f81928c
ARG BENCHMARKUTILS_COMMIT=95344dde3531e073adc36030dc530b5e1fa034f6
ARG SEMGREP_RULES_COMMIT=a5ad1714f00c9f7fde980cab0ea1d6dc6d414fd2

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_RETRIES=10 \
    PIP_DEFAULT_TIMEOUT=60 \
    JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 \
    MAVEN_HOME=/opt/maven \
    SPOTBUGS_HOME=/opt/spotbugs \
    PMD_HOME=/opt/pmd \
    BENCHMARK_DIR=/opt/BenchmarkJava \
    SEMGREP_RULES_DIR=/opt/semgrep-rules \
    SEMGREP_SEND_METRICS=off \
    SEMGREP_ENABLE_VERSION_CHECK=0
ENV PATH=/opt/maven/bin:/opt/spotbugs/bin:/opt/pmd/bin:$PATH

COPY docker/retry.sh /usr/local/bin/retry
COPY docker/fetch.sh /usr/local/bin/fetch
COPY docker/fetch-commit.sh /usr/local/bin/fetch-commit
RUN chmod +x /usr/local/bin/retry /usr/local/bin/fetch /usr/local/bin/fetch-commit

# --- OS packages -------------------------------------------------------------
# Keep downloaded .deb files in the cache mount (the base image deletes them by default).
RUN rm -f /etc/apt/apt.conf.d/docker-clean \
    && printf 'Binary::apt::APT::Keep-Downloaded-Packages "true";\nAcquire::Retries "10";\nAcquire::http::Timeout "60";\n' \
       > /etc/apt/apt.conf.d/80build
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    retry 6 sh -c 'apt-get update && apt-get install -y --no-install-recommends \
        openjdk-17-jdk-headless git curl ca-certificates unzip make time procps jq' \
    && java -version

# --- Maven -------------------------------------------------------------------
RUN --mount=type=cache,target=/dl \
    fetch https://repo1.maven.org/maven2/org/apache/maven/apache-maven/${MAVEN_VERSION}/apache-maven-${MAVEN_VERSION}-bin.tar.gz /tmp/maven.tgz \
    && tar -xzf /tmp/maven.tgz -C /opt && mv /opt/apache-maven-${MAVEN_VERSION} /opt/maven && rm /tmp/maven.tgz \
    && mvn -v

# --- SpotBugs + FindSecBugs --------------------------------------------------
RUN --mount=type=cache,target=/dl \
    fetch https://github.com/spotbugs/spotbugs/releases/download/${SPOTBUGS_VERSION}/spotbugs-${SPOTBUGS_VERSION}.tgz /tmp/spotbugs.tgz \
    && tar -xzf /tmp/spotbugs.tgz -C /opt && mv /opt/spotbugs-${SPOTBUGS_VERSION} /opt/spotbugs && rm /tmp/spotbugs.tgz \
    && chmod +x /opt/spotbugs/bin/spotbugs \
    && fetch https://repo1.maven.org/maven2/com/h3xstream/findsecbugs/findsecbugs-plugin/${FINDSECBUGS_VERSION}/findsecbugs-plugin-${FINDSECBUGS_VERSION}.jar \
             /opt/spotbugs/findsecbugs-plugin.jar

# --- PMD ---------------------------------------------------------------------
RUN --mount=type=cache,target=/dl \
    fetch https://github.com/pmd/pmd/releases/download/pmd_releases%2F${PMD_VERSION}/pmd-dist-${PMD_VERSION}-bin.zip /tmp/pmd.zip \
    && unzip -q /tmp/pmd.zip -d /opt && mv /opt/pmd-bin-${PMD_VERSION} /opt/pmd && rm /tmp/pmd.zip

# --- Semgrep (own venv so its pinned deps do not clash with ours) -------------
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m venv /opt/semgrep-venv \
    && retry 4 /opt/semgrep-venv/bin/pip install semgrep==${SEMGREP_VERSION} \
    && ln -s /opt/semgrep-venv/bin/semgrep /usr/local/bin/semgrep \
    && semgrep --version

# --- Semgrep community rules (pinned; not redistributed in our repo) ----------
RUN fetch-commit https://github.com/semgrep/semgrep-rules.git ${SEMGREP_RULES_COMMIT} /opt/semgrep-rules

# --- Maven builds: artifacts go to a cache mount during the build, then are copied
#     into the image (~/.m2) so the container works offline afterwards.
ENV MVN_BUILD="mvn -B -q -Dspotless.skip=true -Dspotless.apply.skip=true -Dspotless.check.skip=true -Dmaven.repo.local=/m2cache -Daether.connector.http.retryHandler.count=5"

# BenchmarkUtils (official scorecard generator, Maven plugin)
RUN --mount=type=cache,target=/m2cache \
    fetch-commit https://github.com/OWASP-Benchmark/BenchmarkUtils.git ${BENCHMARKUTILS_COMMIT} /opt/BenchmarkUtils \
    && cd /opt/BenchmarkUtils \
    && retry 4 $MVN_BUILD install -DskipTests

# OWASP Benchmark for Java (compiled once)
RUN --mount=type=cache,target=/m2cache \
    fetch-commit https://github.com/OWASP-Benchmark/BenchmarkJava.git ${BENCHMARK_COMMIT} /opt/BenchmarkJava \
    && cd /opt/BenchmarkJava \
    && retry 4 $MVN_BUILD compile \
    && retry 4 $MVN_BUILD dependency:build-classpath -Dmdep.outputFile=/opt/BenchmarkJava/classpath.txt \
    && mkdir -p /root/.m2 && cp -r /m2cache /root/.m2/repository \
    && sed -i 's#/m2cache#/root/.m2/repository#g' /opt/BenchmarkJava/classpath.txt

# --- CodeQL (Java bundle: CLI + Java query packs, so it runs offline) ---------
# Declared here, not at the top, so that adding it does not invalidate the layers above.
# License: CodeQL CLI terms allow use for academic research and on open-source code.
ARG CODEQL_VERSION=2.27.6
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    retry 6 sh -c 'apt-get update && apt-get install -y --no-install-recommends zstd'
RUN --mount=type=cache,target=/dl \
    fetch https://github.com/github/codeql-action/releases/download/codeql-bundle-v${CODEQL_VERSION}/codeql-bundle-java-linux64.tar.zst /tmp/codeql.tar.zst \
    && tar --zstd -xf /tmp/codeql.tar.zst -C /opt && rm /tmp/codeql.tar.zst \
    && /opt/codeql/codeql version
ENV PATH=/opt/codeql:$PATH

# LaTeX is added in phase 6 (paper) as a separate stage, to keep this image light.

# --- Python deps (last: changes most often) ----------------------------------
COPY requirements.txt /tmp/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    retry 4 pip install -r /tmp/requirements.txt

# Versions visible at run time (for results/env.json)
ENV TOOL_VERSIONS="maven=${MAVEN_VERSION} spotbugs=${SPOTBUGS_VERSION} findsecbugs=${FINDSECBUGS_VERSION} pmd=${PMD_VERSION} semgrep=${SEMGREP_VERSION} benchmark=${BENCHMARK_COMMIT} benchmarkutils=${BENCHMARKUTILS_COMMIT} semgrep_rules=${SEMGREP_RULES_COMMIT} codeql=${CODEQL_VERSION}"

WORKDIR /work
CMD ["bash"]
