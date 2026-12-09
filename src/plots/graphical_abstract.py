"""Graphical abstract: problem -> model -> result, from the same result files as the paper.

Output: paper/graphical_abstract.pdf and .png.   Run: python -m src.plots.graphical_abstract
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

from .figures import C, GREY, GREY_DARK, INK, INK2  # noqa: E402  (also applies the shared rcParams)

OUT = Path("paper")


def main():
    e1 = pd.read_csv("results/e1_main.csv")
    b = e1[e1.budget_frac.isna()].set_index("method")
    full = e1[e1.budget_frac == 1.0].set_index("method")
    rows = [("All 46 rules", b.loc["B1 all rules"], GREY),
            ("Best single tool (CodeQL)", b.loc["B2 CodeQL (security-extended)"], GREY_DARK),
            ("Greedy heuristic", full.loc["Greedy"], C["Greedy"]),
            ("Optimal selection (MILP)", full.loc["MILP"], C["MILP"])]

    fig = plt.figure(figsize=(9.0, 3.7))
    fig.text(0.015, 0.93, "Which static-analysis rules should a CI pipeline run?", fontsize=13, weight="bold", color=INK)
    fig.text(0.015, 0.875, "Budget-constrained selection of SAST rules as a mixed-integer program  ·  "
             "OWASP Benchmark for Java, 2,740 labelled cases", fontsize=8.5, color=INK2)

    def box(x, w, title, lines, y=0.08, h=0.70):
        ax = fig.add_axes([x, y, w, h])
        ax.axis("off")
        ax.add_patch(FancyBboxPatch((0.0, 0.0), 1, 1, boxstyle="round,pad=0,rounding_size=0.04",
                                    fc="#f6f6f6", ec="#dddddd", lw=0.8, transform=ax.transAxes))
        ax.text(0.06, 0.9, title, fontsize=10, weight="bold", color=INK, va="top", transform=ax.transAxes)
        ax.text(0.06, 0.76, lines, fontsize=8, color=INK, va="top", linespacing=1.55, transform=ax.transAxes)
        return ax

    box(0.015, 0.25, "1  Measure",
        "3 SAST tools: Semgrep,\nSpotBugs+FindSecBugs, CodeQL\n\n46 candidate rules, 290 timed runs\n\n"
        "Scan time is not additive:\ntool start-up and shared analysis\nengines are fixed charges")
    box(0.285, 0.25, "2  Optimize",
        "max  TPR − FPR\n(= official Benchmark score)\n\ns.t. rule → engine → tool\n"
        f"      scan time ≤ budget B\n\nMILP, solved exactly\nby HiGHS in {full.loc['MILP', 'runtime_sec']:.1f} s")
    for x0 in (0.268, 0.538):
        fig.patches.append(FancyArrowPatch((x0, 0.43), (x0 + 0.014, 0.43), transform=fig.transFigure,
                                           arrowstyle="-|>", mutation_scale=12, color=INK2, lw=1.2))

    ax = fig.add_axes([0.555, 0.08, 0.43, 0.70])
    ax.add_patch(FancyBboxPatch((0.0, 0.0), 1, 1, boxstyle="round,pad=0,rounding_size=0.04",
                                fc="#f6f6f6", ec="#dddddd", lw=0.8, transform=ax.transAxes, zorder=0))
    ax.axis("off")
    ax.text(0.04, 0.9, "3  Result", fontsize=10, weight="bold", color=INK, va="top", transform=ax.transAxes)
    inner = fig.add_axes([0.725, 0.21, 0.24, 0.44])
    y = range(len(rows))
    for i, (lab, r, col) in enumerate(rows):
        inner.barh(i, r.score, color=col, height=0.55)
        inner.text(r.score + 0.015, i, f"{r.score:.3f}", va="center", fontsize=8, color=INK,
                   weight="bold" if "MILP" in lab else "normal")
        fig.text(0.72, 0.21 + 0.44 * (i + 0.5) / len(rows), f"{lab}\nFPR {r.fpr:.2f} · {r.cost_sec:.0f} s",
                 ha="right", va="center", fontsize=7.2, color=INK, linespacing=1.3)
    inner.set_xlim(0, 0.85)
    inner.set_ylim(-0.5, len(rows) - 0.5)
    inner.set_yticks([])
    inner.set_xticks([0, 0.2, 0.4, 0.6, 0.8])
    inner.tick_params(labelsize=7)
    inner.set_xlabel("Benchmark score (TPR − FPR)", fontsize=7.5)
    inner.grid(axis="y", visible=False)
    inner.set_facecolor("none")
    for side in ("left",):
        inner.spines[side].set_color(GREY)
    fig.savefig(OUT / "graphical_abstract.pdf")
    fig.savefig(OUT / "graphical_abstract.png", dpi=200)
    print("wrote paper/graphical_abstract.{pdf,png}")


if __name__ == "__main__":
    main()
