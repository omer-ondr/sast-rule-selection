"""All paper figures, drawn from results/*.csv only (no number is typed by hand).

Output: paper/figures/*.pdf (vector, IEEE single-column width 3.5 in).   Run: python -m src.plots.figures

Colour: one fixed categorical order for methods across all figures (MILP blue, greedy orange,
greedy+bundle aqua, B4 yellow, local search magenta, MILP from local search green, MILP from greedy
violet); baselines and bounds are neutral greys. The palette passes the
colour-vision-deficiency checks of the dataviz validator; three slots are below 3:1 contrast on
white, so every series also has its own marker and a direct label (readable in greyscale print).
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

RES = Path("results")
OUT = Path("paper/figures")

C = {"MILP": "#257de0", "Greedy": "#f47230", "Greedy+bundle": "#00b894", "B4 filter heuristic": "#f2a600",
     "Local search": "#ee7fac", "MILP (local-search start)": "#008a17", "MILP (greedy start)": "#6a4ce2"}
MARK = {"MILP": "o", "Greedy": "s", "Greedy+bundle": "^", "B4 filter heuristic": "D", "MILP (greedy start)": "v",
        "Local search": "P", "MILP (local-search start)": "o"}
LABEL = {"MILP": "MILP", "Greedy": "Greedy", "Greedy+bundle": "Greedy+bundle", "B4 filter heuristic": "Filter (B4)",
         "MILP (greedy start)": "MILP, greedy start", "Local search": "Local search",
         "MILP (local-search start)": "MILP, local-search start"}
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
GREY_DARK, GREY = "#555555", "#9c9c9c"
W = 3.5  # IEEE column width, inches

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 7.5, "axes.labelsize": 7.5, "axes.titlesize": 7.5,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 6.8,
    "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.6,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.5, "axes.axisbelow": True,
    "lines.linewidth": 1.4, "lines.markersize": 3.6, "legend.frameon": False,
    "pdf.fonttype": 42, "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
})


PNG_DIR = None  # set by --png DIR: also write PNG previews there


def _save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.pdf")
    if PNG_DIR:
        fig.savefig(Path(PNG_DIR) / f"{name}.png", dpi=220)
    plt.close(fig)
    print(f"wrote {OUT / name}.pdf")


def _baselines():
    e1 = pd.read_csv(RES / "e1_main.csv")
    b = e1[e1.budget_frac.isna()].set_index("method")
    return {"All rules (B1)": b.loc["B1 all rules"],
            "CodeQL": b.loc["B2 CodeQL (security-extended)"],
            "Semgrep": b.loc["B2 Semgrep (p/security-audit)"],
            "SpotBugs+FSB": b.loc["B2 SpotBugs+FindSecBugs"]}


def fig_budget():
    """E3: score vs scan-time budget, all methods, LP bound and the default configurations."""
    e3 = pd.read_csv(RES / "e3_budget.csv")
    fig, ax = plt.subplots(figsize=(W, 2.35))
    lp = e3[e3.method == "LP relaxation"].sort_values("budget_sec")
    ax.plot(lp.budget_sec, lp.lp_value, color=GREY, lw=1.0, ls=(0, (3, 2)), zorder=1)
    ax.text(lp.budget_sec.iloc[-1], lp.lp_value.iloc[-1] + 0.012, "LP bound", color=INK2, fontsize=6.3,
            ha="right", va="bottom")
    for m in ["MILP", "Local search", "Greedy+bundle", "Greedy", "B4 filter heuristic"]:
        d = e3[e3.method == m].sort_values("budget_sec")
        big = m == "MILP"  # drawn first and larger, so a tie with local search stays visible
        ax.plot(d.budget_sec, d.score, color=C[m], marker=MARK[m], ms=4.6 if big else 3.4, lw=1.8 if big else 1.1,
                label=LABEL[m], zorder=2 if big else 3, markeredgecolor="white", markeredgewidth=0.4)
    # default configurations, labelled in the free area above the curves with a leader line
    place = {"SpotBugs+FSB": (12, 0.60), "Semgrep": (52, 0.65), "CodeQL": (112, 0.62), "All rules (B1)": (222, 0.53)}
    for name, b in _baselines().items():
        ax.plot(b.cost_sec, b.score, marker="X", color=GREY_DARK, ms=5, ls="none", zorder=4,
                markeredgecolor="white", markeredgewidth=0.5)
        ax.annotate(name, (b.cost_sec, b.score), xytext=place[name], textcoords="data",
                    ha="right" if name.startswith(("All", "CodeQL")) else "left", va="center", fontsize=6.3,
                    color=INK2, arrowprops=dict(arrowstyle="-", color=GREY, lw=0.5, shrinkA=1, shrinkB=3))
    ax.set_xlabel("Scan-time budget B (s, single-threaded)")
    ax.set_ylabel("Benchmark score (TPR − FPR)")
    ax.set_ylim(0, 0.8)
    ax.set_xlim(0, 230)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=5, handlelength=1.4, columnspacing=0.7)
    _save(fig, "budget")


def fig_pareto():
    """E2: exact TPR/FPR front (ε-constraint) vs weighted-sum greedy points and the defaults."""
    e2 = pd.read_csv(RES / "e2_pareto.csv")
    fig, ax = plt.subplots(figsize=(W, 2.45))
    # iso-score lines TPR - FPR = s
    for s in (0.2, 0.4, 0.6, 0.8):
        x = np.linspace(0, 0.7, 2)
        ax.plot(x, x + s, color=GRID, lw=0.8, zorder=0)

    eps = e2[e2.method == "MILP eps-constraint"].drop_duplicates(["tpr", "fpr"]).sort_values("fpr")
    # keep non-dominated points
    front = eps[eps.tpr >= eps.tpr.cummax() - 1e-12]
    ax.plot(front.fpr, front.tpr, color=C["MILP"], drawstyle="steps-post", marker="o", ms=2.6, lw=1.2,
            label="Exact front (MILP, ε-constraint)", zorder=3)
    for m in ["Greedy", "Greedy+bundle"]:
        d = e2[e2.method == m].drop_duplicates(["tpr", "fpr"])
        ax.plot(d.fpr, d.tpr, ls="none", marker=MARK[m], color=C[m], ms=3.8, label=f"{LABEL[m]} (λ sweep)",
                markeredgecolor="white", markeredgewidth=0.4, zorder=4)
    best = e2[(e2.method == "MILP") & (np.isclose(e2.lam, 1.0))].iloc[0]
    ax.plot(best.fpr, best.tpr, marker="*", color=C["MILP"], ms=9, ls="none", markeredgecolor="white",
            markeredgewidth=0.5, zorder=5)
    ax.annotate(f"max score {best.score:.3f}\n(MILP optimum, λ = 1)", (best.fpr, best.tpr), xytext=(0.0, 1.0),
                textcoords="data", fontsize=6.3, color=INK, va="center",
                arrowprops=dict(arrowstyle="-", color=GREY, lw=0.5, shrinkA=1, shrinkB=4))
    place = {"CodeQL": (0.36, 0.79), "Semgrep": (0.445, 0.845), "SpotBugs+FSB": (0.62, 0.79), "All rules (B1)": (0.69, 0.915)}
    for name, b in _baselines().items():
        ax.plot(b.fpr, b.tpr, marker="X", color=GREY_DARK, ms=5, ls="none", zorder=4,
                markeredgecolor="white", markeredgewidth=0.5)
        ax.annotate(name, (b.fpr, b.tpr), xytext=place[name], textcoords="data", fontsize=6.3, color=INK2,
                    ha={"All rules (B1)": "right", "Semgrep": "left"}.get(name, "center"), va="top",
                    arrowprops=dict(arrowstyle="-", color=GREY, lw=0.5, shrinkA=1, shrinkB=3))
    ax.set_xlabel("False-positive rate (category-averaged)")
    ax.set_ylabel("True-positive rate")
    ax.set_xlim(-0.01, 0.7)
    ax.set_ylim(0.3, 1.04)
    ax.legend(loc="lower right", bbox_to_anchor=(1.0, 0.02))
    _save(fig, "pareto")


def fig_categories():
    """E6: per-category score of the optimal selection vs the best single tool and all rules."""
    e6 = pd.read_csv(RES / "e6_per_category.csv")
    e6["score"] = e6.tpr - e6.fpr
    cfg = [("B1 all rules", "All rules (B1)", GREY, "X", 7.0), ("B2 CodeQL (security-extended)", "CodeQL alone", GREY_DARK, "s", 6.0),
           ("MILP 100% budget", "MILP selection", C["MILP"], "o", 4.2)]  # larger marks behind: ties stay visible
    order = e6[e6.config == "MILP 100% budget"].sort_values("score").category.tolist()
    names = {"cmdi": "Command inj.", "crypto": "Weak cipher", "hash": "Weak hash", "ldapi": "LDAP inj.",
             "pathtraver": "Path traversal", "securecookie": "Insecure cookie", "sqli": "SQL inj.",
             "trustbound": "Trust boundary", "weakrand": "Weak random", "xpathi": "XPath inj.", "xss": "XSS"}
    fig, ax = plt.subplots(figsize=(W, 2.6))
    y = np.arange(len(order))
    vals = {c: e6[e6.config == c].set_index("category").score.reindex(order).values for c, *_ in cfg}
    for i in range(len(order)):  # connector from worst to best
        v = [vals[c][i] for c, *_ in cfg]
        ax.plot([min(v), max(v)], [y[i], y[i]], color=GRID, lw=2.2, zorder=1, solid_capstyle="round")
    for k, (c, lab, col, mk, ms) in enumerate(cfg):
        ax.plot(vals[c], y, ls="none", marker=mk, color=col, ms=ms, label=lab, zorder=3 + k,
                markeredgecolor="white", markeredgewidth=0.6)
    ax.set_yticks(y, [names[c] for c in order])
    ax.set_xlabel("Score in category (TPR − FPR)")
    ax.set_xlim(-0.05, 1.05)
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right", handletextpad=0.3)
    _save(fig, "categories")


def fig_scalability():
    """E5: runtime and quality vs number of rules (synthetic instances, 5 per size, 300 s limit)."""
    e5 = pd.read_csv(RES / "e5_scalability.csv")
    g = e5[e5.method.isin(["Greedy", "Greedy+singleton", "Greedy+bundle"])]
    best_g = g.loc[g.groupby(["n_rules", "seed"]).objective.idxmax()].assign(method="Best greedy")
    e5 = pd.concat([e5, best_g])
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(W, 2.0), gridspec_kw={"wspace": 0.42})
    # the greedy-start line is drawn wide underneath, so where both MILP variants coincide both stay visible
    series = [("MILP (local-search start)", C["MILP (local-search start)"], "o", "MILP, local-search start",
               3.0, 5.4, 1),
              ("MILP (greedy start)", C["MILP (greedy start)"], "v", "MILP, greedy start", 1.8, 4.0, 2),
              ("MILP", C["MILP"], "o", "MILP (cold start)", 1.0, 2.8, 3),
              ("Local search", C["Local search"], "P", "Local search", 1.2, 3.6, 4),
              ("Best greedy", C["Greedy"], "s", "Best greedy", 1.2, 3.4, 3)]
    for m, col, mk, lab, lw, ms, z in series:
        d = e5[e5.method == m]
        t = d.groupby("n_rules").runtime_sec.median()
        a1.plot(t.index, t.values, color=col, marker=mk, label=lab, lw=lw, ms=ms, zorder=z,
                markeredgecolor="white", markeredgewidth=0.4)
        # quality: objective relative to the best upper bound; an instance without a solution counts as 0
        q = d.assign(rel=(d.objective / d.upper_bound).fillna(0.0)).groupby("n_rules").rel.mean()
        a2.plot(q.index, 100 * q.values, color=col, marker=mk, lw=lw, ms=ms, zorder=z,
                markeredgecolor="white", markeredgewidth=0.4)
    a1.axhline(300, color=GREY, lw=0.8, ls=(0, (3, 2)))
    a1.text(52, 420, "300 s limit", fontsize=6, color=INK2)
    a1.set_ylim(1e-3, 3e3)
    for a in (a1, a2):
        a.set_xscale("log")
        a.set_xticks([50, 100, 200, 500, 1000, 2000], ["50", "", "200", "500", "1k", "2k"])
        a.minorticks_off()
        a.set_xlabel("Rules |R|")
    a1.set_yscale("log")
    a1.set_ylabel("Median runtime (s)")
    a2.set_ylabel("Objective / upper bound (%)")
    fail = e5[(e5.method == "MILP") & e5.objective.isna()].groupby("n_rules").size()
    for n, k in fail.items():
        a2.annotate(f"cold MILP: no\nincumbent on {k}/5", (n, 100 * e5[(e5.method == 'MILP') & (e5.n_rules == n)]
                    .assign(rel=lambda d: (d.objective / d.upper_bound).fillna(0)).rel.mean()),
                    xytext=(-7, 4), textcoords="offset points", ha="right", va="bottom", fontsize=5.8, color=INK2)
    h, lab = a1.get_legend_handles_labels()
    order = [2, 1, 0, 3, 4]
    fig.legend([h[i] for i in order], [lab[i] for i in order], loc="lower center", bbox_to_anchor=(0.5, 0.88),
               ncol=3, fontsize=6.3, handlelength=1.6, columnspacing=0.8)
    _save(fig, "scalability")


def fig_cost():
    """E7b: predicted vs measured scan time of every selected configuration (k = 3 runs each)."""
    e7 = pd.read_csv(RES / "e7b_real_runs.csv")
    g = e7.groupby(["method", "budget_frac"], dropna=False).agg(pred=("pred_sec", "first"), real=("real_sec", "mean"),
                                                                lo=("real_sec", "min"), hi=("real_sec", "max")).reset_index()
    fig, ax = plt.subplots(figsize=(W, 2.3))
    lim = [0, 235]
    ax.plot(lim, lim, color=GREY, lw=0.8, zorder=1)
    ax.fill_between(lim, [0.9 * v for v in lim], [1.1 * v for v in lim], color="#f0f0f0", zorder=0, lw=0)
    ax.errorbar(g.pred, g.real, yerr=[g.real - g.lo, g.hi - g.real], fmt="o", color=C["MILP"], ms=3.6,
                elinewidth=0.8, capsize=1.5, markeredgecolor="white", markeredgewidth=0.4, zorder=3)
    mape = e7.rel_err.abs().mean()
    bias = e7.rel_err.mean()
    bias = 0.0 if abs(bias) < 5e-4 else bias  # no "-0.0 %"
    ax.text(232, 6, f"{len(g)} configurations, 3 runs each\nmean |error| {mape:.1%}, bias {bias:+.1%}\n"
            "grey band: ±10 %", fontsize=6.3, color=INK, va="bottom", ha="right")
    ax.set_xlim(lim)
    ax.set_ylim(lim)
    ax.set_aspect("equal")
    ax.set_xlabel("Predicted scan time (s)")
    ax.set_ylabel("Measured scan time (s)")
    _save(fig, "cost")


def fig_ablation():
    """E8: true score of the selection the MILP makes when it is fed a naive model."""
    e8 = pd.read_csv(RES / "e8_model_ablation.csv")
    fig, ax = plt.subplots(figsize=(W, 1.95))
    series = [("validated models", "Validated models (ours)", C["MILP"], "o", 2.4, 3),
              ("additive detection", "Detections assumed additive", C["Greedy+bundle"], "^", 1.2, 4),
              ("additive cost (M0)", "Scan time assumed additive (M0)", C["Greedy"], "s", 1.2, 4)]
    for m, lab, col, mk, lw, z in series:
        d = e8[e8.model == m].sort_values("budget_sec")
        ax.plot(d.budget_sec, d.true_score, color=col, marker=mk, lw=lw, label=lab, zorder=z, ms=3.2,
                markeredgecolor="white", markeredgewidth=0.4)
    ax.set_xlabel("Scan-time budget B (s)")
    ax.set_ylabel("True score of the selection")
    ax.set_ylim(0.1, 0.75)
    ax.set_xlim(0, 230)
    ax.legend(loc="lower right")
    _save(fig, "ablation")


def main():
    import argparse
    global PNG_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument("--png", help="also write PNG previews to this directory")
    PNG_DIR = ap.parse_args().png
    fig_budget()
    fig_pareto()
    fig_categories()
    fig_scalability()
    fig_cost()
    fig_ablation()


if __name__ == "__main__":
    main()
