# One image for the whole pipeline: SAST tools, OWASP Benchmark, Python solvers, LaTeX.
# All versions are pinned here; they are also written to results/env.json at run time.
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
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 \
    MAVEN_HOME=/opt/maven \
    SPOTBUGS_HOME=/opt/spotbugs \
    PMD_HOME=/opt/pmd \
    BENCHMARK_DIR=/opt/BenchmarkJava \
    SEMGREP_RULES_DIR=/opt/semgrep-rules \
    SEMGREP_SEND_METRICS=off \
    SEMGREP_ENABLE_VERSION_CHECK=0
ENV PATH=/opt/maven/bin:/opt/spotbugs/bin:/opt/pmd/bin:$PATH

# --- OS packages -------------------------------------------------------------
RUN apt-get update && apt-get install -y --no-install-recommends \
        openjdk-17-jdk-headless git curl ca-certificates unzip make time procps jq \
    && rm -rf /var/lib/apt/lists/*

# --- Maven -------------------------------------------------------------------
RUN curl -fsSL https://archive.apache.org/dist/maven/maven-3/${MAVEN_VERSION}/binaries/apache-maven-${MAVEN_VERSION}-bin.tar.gz \
      | tar -xz -C /opt && mv /opt/apache-maven-${MAVEN_VERSION} /opt/maven

# --- SpotBugs + FindSecBugs --------------------------------------------------
RUN curl -fsSL https://github.com/spotbugs/spotbugs/releases/download/${SPOTBUGS_VERSION}/spotbugs-${SPOTBUGS_VERSION}.tgz \
      | tar -xz -C /opt && mv /opt/spotbugs-${SPOTBUGS_VERSION} /opt/spotbugs \
    && chmod +x /opt/spotbugs/bin/spotbugs \
    && curl -fsSL -o /opt/spotbugs/findsecbugs-plugin.jar \
       https://repo1.maven.org/maven2/com/h3xstream/findsecbugs/findsecbugs-plugin/${FINDSECBUGS_VERSION}/findsecbugs-plugin-${FINDSECBUGS_VERSION}.jar

# --- PMD ---------------------------------------------------------------------
RUN curl -fsSL -o /tmp/pmd.zip https://github.com/pmd/pmd/releases/download/pmd_releases%2F${PMD_VERSION}/pmd-dist-${PMD_VERSION}-bin.zip \
    && unzip -q /tmp/pmd.zip -d /opt && mv /opt/pmd-bin-${PMD_VERSION} /opt/pmd && rm /tmp/pmd.zip

# --- Semgrep (own venv so its pinned deps do not clash with ours) -------------
RUN python -m venv /opt/semgrep-venv \
    && /opt/semgrep-venv/bin/pip install semgrep==${SEMGREP_VERSION} \
    && ln -s /opt/semgrep-venv/bin/semgrep /usr/local/bin/semgrep \
    && ln -s /opt/semgrep-venv/bin/pysemgrep /usr/local/bin/pysemgrep || true

# Helper: shallow-fetch one exact commit of a GitHub repo
RUN printf '#!/bin/sh\nset -e\nmkdir -p "$3" && cd "$3" && git init -q && git remote add origin "$1" && git fetch -q --depth 1 origin "$2" && git checkout -q FETCH_HEAD\n' \
      > /usr/local/bin/fetch-commit && chmod +x /usr/local/bin/fetch-commit

# --- Semgrep community rules (pinned; not redistributed in our repo) ----------
RUN fetch-commit https://github.com/semgrep/semgrep-rules.git ${SEMGREP_RULES_COMMIT} /opt/semgrep-rules

# --- BenchmarkUtils (official scorecard generator, Maven plugin) -------------
RUN fetch-commit https://github.com/OWASP-Benchmark/BenchmarkUtils.git ${BENCHMARKUTILS_COMMIT} /opt/BenchmarkUtils \
    && cd /opt/BenchmarkUtils && mvn -q -B install -DskipTests -Dspotless.check.skip=true

# --- OWASP Benchmark for Java (compiled once; deps cached in ~/.m2) ----------
RUN fetch-commit https://github.com/OWASP-Benchmark/BenchmarkJava.git ${BENCHMARK_COMMIT} /opt/BenchmarkJava \
    && cd /opt/BenchmarkJava && mvn -q -B compile \
    && mvn -q -B dependency:build-classpath -Dmdep.outputFile=/opt/BenchmarkJava/classpath.txt

# --- LaTeX (IEEEtran) --------------------------------------------------------
RUN apt-get update && apt-get install -y --no-install-recommends \
        latexmk texlive-latex-base texlive-latex-recommended texlive-latex-extra \
        texlive-fonts-recommended texlive-publishers texlive-science \
    && rm -rf /var/lib/apt/lists/*

# --- Python deps (last: changes most often) ----------------------------------
COPY requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt

# Versions visible at run time (for results/env.json)
ENV TOOL_VERSIONS="maven=${MAVEN_VERSION} spotbugs=${SPOTBUGS_VERSION} findsecbugs=${FINDSECBUGS_VERSION} pmd=${PMD_VERSION} semgrep=${SEMGREP_VERSION} benchmark=${BENCHMARK_COMMIT} benchmarkutils=${BENCHMARKUTILS_COMMIT} semgrep_rules=${SEMGREP_RULES_COMMIT}"

WORKDIR /work
CMD ["bash"]
