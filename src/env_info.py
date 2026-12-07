"""Print hardware/software info as JSON (written to results/env.json by `make env`)."""
import json
import os
import platform
import subprocess
import sys
from importlib import metadata


def _cmd(args, contains=None):
    """First output line of a command (or the first line containing `contains`)."""
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=120)
        lines = (out.stdout + out.stderr).strip().splitlines()
        if contains:
            lines = [ln for ln in lines if contains in ln] or lines
        return lines[0].strip()
    except Exception as exc:  # tool missing
        return f"unavailable ({exc.__class__.__name__})"


def _cpu_model():
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor()


def _mem_gb():
    try:
        with open("/proc/meminfo") as f:
            kb = int(f.readline().split()[1])
        return round(kb / 1024**2, 2)
    except OSError:
        return None


def _cgroup_cpus():
    try:
        quota, period = open("/sys/fs/cgroup/cpu.max").read().split()
        return None if quota == "max" else int(quota) / int(period)
    except OSError:
        return None


def main():
    pkgs = ["numpy", "pandas", "scipy", "highspy", "ortools", "matplotlib"]
    info = {
        "cpu_model": _cpu_model(),
        "logical_cpus_visible": os.cpu_count(),
        "cpu_limit_cgroup": _cgroup_cpus(),
        "mem_total_gb": _mem_gb(),
        "os": platform.platform(),
        "python": sys.version.split()[0],
        "packages": {p: _safe_version(p) for p in pkgs},
        "tools": {
            "java": _cmd(["java", "-version"]),
            "maven": _cmd(["mvn", "-v"]),
            "semgrep": _cmd(["semgrep", "--version"]),
            "spotbugs": _cmd(["spotbugs", "-textui", "-version"]),
            "pmd": _cmd(["pmd", "--version"], contains="PMD"),
        },
        "pinned_versions": dict(kv.split("=", 1) for kv in os.environ.get("TOOL_VERSIONS", "").split()),
        "docker_image": os.environ.get("IMAGE_DIGEST", "set IMAGE_DIGEST to record"),
    }
    print(json.dumps(info, indent=2))


def _safe_version(pkg):
    try:
        return metadata.version(pkg)
    except metadata.PackageNotFoundError:
        return None


if __name__ == "__main__":
    main()
