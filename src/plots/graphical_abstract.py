"""Graphical abstract: measure -> optimize -> result, from the same result files as the paper.

Output: paper/graphical_abstract.pdf and .png.   Run: python -m src.plots.graphical_abstract
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

from .figures import C, GREY, GREY_DARK, INK, INK2  # noqa: E402  (also applies the shared rcParams)

OUT = Path("paper")


def _panel(fig, x, w, title, y=0.06, h=0.74):
    ax = fig.add_axes([x, y, w, h])
    ax.axis("off")
    ax.add_patch(FancyBboxPatch((0.0, 0.0), 1, 1, boxstyle="round,pad=0,rounding_size=0.04",
                                fc="#f6f6f6", ec="#dddddd", lw=0.8, transform=ax.transAxes, zorder=0))
    ax.text(0.06, 0.93, title, fontsize=10, weight="bold", color=INK, va="top", transform=ax.transAxes)
    return ax


def _mini_bars(ax, labels, values, colors, fmt, xmax, xlabel):
    for i, (lab, v, col) in enumerate(zip(labels, values, colors)):
        ax.barh(i, v, color=col, height=0.6)
        ax.text(v + 0.02 * xmax, i, fmt(v), va="center", fontsize=7, color=INK)
        ax.text(-0.03 * xmax, i, lab, va="center", ha="right", fontsize=7, color=INK)
    ax.set_xlim(0, xmax)
    ax.set_ylim(-0.6, len(labels) - 0.4)
    ax.invert_yaxis()
    ax.set_yticks([])
    ax.tick_params(labelsize=6.5)
    ax.set_xlabel(xlabel, fontsize=6.8)
    ax.grid(axis="y", visible=False)
    ax.set_facecolor("none")


def main():
    e1 = pd.read_csv("results/e1_main.csv")
    b = e1[e1.budget_frac.isna()].set_index("method")
    full = e1[e1.budget_frac == 1.0].set_index("method")
    inst = json.loads(Path("data/processed/instance.json").read_text())
    runs = {t: pd.read_csv(f"data/raw/costs/{t}_runs.csv") for t in ("semgrep", "spotbugs", "codeql")}
    n_runs = sum(len(d) for d in runs.values())
    sb = runs["spotbugs"]
    solo_sum = sb[sb.kind == "solo"].groupby("units").wall_sec.median().sum()
    measured = sb[sb.kind == "full"].wall_sec.median()
    milp, all_ = full.loc["MILP"], b.loc["B1 all rules"]

    fig = plt.figure(figsize=(9.0, 3.9))
    fig.text(0.015, 0.935, "Which static-analysis rules should a CI pipeline run?", fontsize=13, weight="bold",
             color=INK)
    fig.text(0.015, 0.875, "Budget-constrained selection of SAST rules as a mixed-integer program  ·  "
             f"OWASP Benchmark for Java, {inst['meta']['n_cases']:,} labelled cases", fontsize=8.5, color=INK2)

    # 1 Measure: text plus the key insight, scan time is not additive
    p1 = _panel(fig, 0.015, 0.25, "1  Measure")
    p1.text(0.06, 0.80, f"Semgrep, SpotBugs+FindSecBugs, CodeQL;\n{inst['meta']['n_rules']} rules, {n_runs} timed runs", fontsize=7.0, color=INK, va="top", linespacing=1.5, transform=p1.transAxes)
    p1.text(0.06, 0.60, "Scan time is not additive\n(shared engines = fixed charges)", fontsize=7.6, color=INK,
            weight="bold", va="top", linespacing=1.4, transform=p1.transAxes)
    a1 = fig.add_axes([0.125, 0.17, 0.115, 0.2])
    _mini_bars(a1, ["sum of solo\nruns", "measured"], [solo_sum, measured], [GREY, C["MILP"]],
               lambda v: f"{v:.0f} s", 420, "SpotBugs, all detectors (s)")

    # 2 Optimize
    p2 = _panel(fig, 0.285, 0.25, "2  Optimize")
    p2.text(0.06, 0.80, "max  TPR − FPR\n(= official Benchmark score)\n\ns.t.  rule → engine → tool\n"
            "       scan time ≤ budget B", fontsize=7.8, color=INK, va="top", linespacing=1.5, transform=p2.transAxes)
    p2.text(0.06, 0.36, f"MILP (HiGHS): optimal and\nproven optimal in {milp.runtime_sec:.0f} s\n\n"
            "Ratio greedy fails on the fixed\ncharge; local search finds this\noptimum, but without a proof",
            fontsize=7.4, color=INK, va="top", linespacing=1.45, transform=p2.transAxes)
    for x0 in (0.268, 0.538):
        fig.patches.append(FancyArrowPatch((x0, 0.43), (x0 + 0.014, 0.43), transform=fig.transFigure,
                                           arrowstyle="-|>", mutation_scale=12, color=INK2, lw=1.2))

    # 3 Result: optimized vs defaults
    p3 = _panel(fig, 0.555, 0.43, "3  Result")
    p3.text(0.04, 0.85, f"vs. all rules:  FPR −{100 * (1 - milp.fpr / all_.fpr):.0f} %,  "
            f"scan time −{100 * (1 - milp.cost_sec / all_.cost_sec):.0f} %", fontsize=8.2, color=C["MILP"],
            weight="bold", va="top", transform=p3.transAxes)
    rows = [("Optimized", None, None),
            ("MILP (optimal)", full.loc["MILP"], C["MILP"]),
            ("Local search", full.loc["Local search"], C["Local search"]),
            ("Greedy (ratio)", full.loc["Greedy"], C["Greedy"]),
            ("Defaults", None, None),
            ("Best tool (CodeQL)", b.loc["B2 CodeQL (security-extended)"], GREY_DARK),
            (f"All {inst['meta']['n_rules']} rules", all_, GREY)]
    inner = fig.add_axes([0.765, 0.16, 0.2, 0.5])
    for i, (lab, r, col) in enumerate(rows):
        if r is None:
            inner.text(-0.36, i, lab, fontsize=7.4, weight="bold", color=INK2, va="center", ha="left",
                       transform=inner.get_yaxis_transform())
            continue
        inner.barh(i, r.score, color=col, height=0.62)
        inner.text(r.score + 0.015, i, f"{r.score:.3f}", va="center", fontsize=7.6, color=INK,
                   weight="bold" if "MILP" in lab else "normal")
        inner.text(-0.02, i, f"{lab}  ·  FPR {r.fpr:.2f} · {r.cost_sec:.0f} s", ha="right", va="center",
                   fontsize=6.9, color=INK, transform=inner.get_yaxis_transform())
    inner.set_xlim(0, 0.85)
    inner.set_ylim(len(rows) - 0.5, -0.5)
    inner.set_yticks([])
    inner.set_xticks([0, 0.2, 0.4, 0.6, 0.8])
    inner.tick_params(labelsize=6.5)
    inner.set_xlabel("Benchmark score (TPR − FPR)", fontsize=7)
    inner.grid(axis="y", visible=False)
    inner.set_facecolor("none")
    inner.spines["left"].set_color(GREY)
    fig.savefig(OUT / "graphical_abstract.pdf")
    fig.savefig(OUT / "graphical_abstract.png", dpi=200)
    print("wrote paper/graphical_abstract.{pdf,png}")


if __name__ == "__main__":
    main()
