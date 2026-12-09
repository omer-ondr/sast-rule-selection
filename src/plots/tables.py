"""LaTeX tables and number macros for the paper, generated from results/*.csv and data/processed/.

Output: paper/generated/{numbers.tex, tab_main.tex, tab_cost.tex}. The paper text uses the macros of
numbers.tex (e.g. \\milpScore) for every result it quotes, so no number is typed by hand.
Run: python -m src.plots.tables
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

RES = Path("results")
OUT = Path("paper/generated")


def f3(x):
    return f"{x:.3f}"


def pct(x, d=1):
    return f"{100 * x:.{d}f}\\,\\%"


def numbers() -> dict[str, str]:
    n = {}
    inst = json.loads(Path("data/processed/instance.json").read_text())
    n["nCases"] = f"{inst['meta']['n_cases']:,}".replace(",", "{,}")
    n["nPos"] = f"{inst['meta']['n_positive']:,}".replace(",", "{,}")
    n["nNeg"] = f"{inst['meta']['n_cases'] - inst['meta']['n_positive']:,}".replace(",", "{,}")
    n["nRules"] = str(inst["meta"]["n_rules"])
    n["nGroups"] = str(inst["meta"]["n_groups"])
    for t in ("semgrep", "spotbugs", "codeql"):
        n[f"nRules{t.capitalize()}"] = str(sum(r["tool"] == t for r in inst["rules"].values()))
        n[f"fixed{t.capitalize()}"] = f"{inst['tools'][t]['fixed_cost_sec']:.1f}"

    e1 = pd.read_csv(RES / "e1_main.csv")
    b = e1[e1.budget_frac.isna()].set_index("method")
    full = e1[e1.budget_frac == 1.0].set_index("method")
    half = e1[e1.budget_frac == 0.5].set_index("method")
    n["budgetFull"] = f"{full.loc['MILP', 'budget_sec']:.0f}"
    n["budgetHalf"] = f"{half.loc['MILP', 'budget_sec']:.0f}"
    m = full.loc["MILP"]
    n.update(milpScore=f3(m.score), milpTPR=f3(m.tpr), milpFPR=f3(m.fpr), milpCost=f"{m.cost_sec:.0f}",
             milpRules=str(int(m.n_rules)), milpSolve=f"{m.runtime_sec:.1f}",
             lpFull=f3(full.loc["LP relaxation", "lp_value"]))
    n["milpHalfScore"] = f3(half.loc["MILP", "score"])
    n["milpHalfCost"] = f"{half.loc['MILP', 'cost_sec']:.0f}"
    n["greedyScore"] = f3(full.loc["Greedy", "score"])
    n["bundleScore"] = f3(full.loc["Greedy+bundle", "score"])
    n["filterScore"] = f3(full.loc["B4 filter heuristic", "score"])
    all_ = b.loc["B1 all rules"]
    n.update(allScore=f3(all_.score), allFPR=f3(all_.fpr), allCost=f"{all_.cost_sec:.0f}")
    cq = b.loc["B2 CodeQL (security-extended)"]
    n.update(codeqlScore=f3(cq.score), codeqlFPR=f3(cq.fpr), codeqlCost=f"{cq.cost_sec:.0f}")
    n["semgrepScore"] = f3(b.loc["B2 Semgrep (p/security-audit)", "score"])
    n["spotbugsScore"] = f3(b.loc["B2 SpotBugs+FindSecBugs", "score"])
    n["unionScore"] = f3(b.loc["B3 union of defaults", "score"])
    n["timeSaving"] = pct(1 - m.cost_sec / all_.cost_sec, 0)
    n["fprReduction"] = pct(1 - m.fpr / all_.fpr, 0)

    e2 = pd.read_csv(RES / "e2_pareto.csv")
    eps = e2[e2.method == "MILP eps-constraint"].drop_duplicates(["tpr", "fpr"])
    n["paretoPoints"] = str(len(eps))
    n["supportedPoints"] = str(len(e2[e2.method == "MILP"].drop_duplicates(["tpr", "fpr"])))
    n["epsMaxSolve"] = f"{e2[e2.method == 'MILP eps-constraint'].runtime_sec.max():.0f}"

    e4 = pd.read_csv(RES / "e4_generalization.csv")
    g = e4[(e4.method == "MILP") & (e4.budget_frac == 1.0)]
    n.update(genTrain=f3(g.train_score.mean()), genTest=f3(g.test_score.mean()), genTestSd=f3(g.test_score.std()),
             genSeeds=str(g.seed.nunique()))
    gg = e4[(e4.method == "Greedy") & (e4.budget_frac == 1.0)]
    n["genGreedyTest"] = f3(gg.test_score.mean())

    e5 = pd.read_csv(RES / "e5_scalability.csv")
    opt = e5[(e5.method == "MILP") & (e5.mip_gap.fillna(1) < 1e-3)].groupby("n_rules").size()
    n["optimalUpTo"] = str(max(k for k, v in opt.items() if v == 5))
    big = e5[(e5.method == "MILP") & (e5.n_rules == 2000)]
    n["coldFail"] = str(int(big.objective.isna().sum()))
    k = e5[(e5.method == "MILP") & (e5.n_rules == 1000)]
    n["gapThousand"] = pct(k.mip_gap.mean(), 0)

    e7 = pd.read_csv(RES / "e7b_real_runs.csv")
    n["realMape"] = pct(e7.rel_err.abs().mean())
    n["realMax"] = pct(e7.rel_err.abs().max())
    n["realRuns"] = str(len(e7))
    n["realConfigs"] = str(e7.groupby(["method", "budget_frac"], dropna=False).ngroups)
    ctl = pd.read_csv(RES / "e7b_control.csv")
    n["controlMedian"] = f"{ctl.wall_sec.median():.1f}"
    c = pd.read_csv("data/processed/cost_models.csv").set_index(["tool", "model"]).mape
    n["mapeAddSpotbugs"] = pct(c["spotbugs", "M0 additive (solo)"], 0)
    n["mapeGroupSpotbugs"] = pct(c["spotbugs", "M2 fitted + engine groups"])
    d = pd.read_csv(RES / "e7c_detection_model.csv").set_index("tool")
    n["soloUnionErr"] = f3(d.loc["spotbugs", "max_abs_score_err_solo_union"])
    n["detRuns"] = str(int(d.runs.min()))
    e8 = pd.read_csv(RES / "e8_model_ablation.csv")
    v = e8.pivot_table(index="budget_frac", columns="model", values="true_score")
    n["abCostFull"] = f3(v.loc[1.0, "additive cost (M0)"])
    n["abCostMeanLoss"] = f3((v["validated models"] - v["additive cost (M0)"]).mean())
    n["abDetMaxLoss"] = f3((v["validated models"] - v["additive detection"]).max())
    n["abDetWorse"] = str(int(((v["validated models"] - v["additive detection"]) > 1e-9).sum()))
    n["abBudgets"] = str(len(v))

    # --- local search, structure of the instance (E1, E3, E9), measurement counts --------------------------
    n["lsScore"] = f3(full.loc["Local search", "score"])
    n["lsCost"] = f"{full.loc['Local search', 'cost_sec']:.0f}"
    q = e1[e1.budget_frac == 0.25].set_index("method")
    n.update(milpQuarter=f3(q.loc["MILP", "score"]), lsQuarter=f3(q.loc["Local search", "score"]),
             budgetQuarter=f"{q.loc['MILP', 'budget_sec']:.0f}")
    n["greedyLoss"] = pct(1 - full.loc["Greedy", "score"] / m.score, 0)
    e3 = pd.read_csv(RES / "e3_budget.csv")
    mi = e3[e3.method == "MILP"].sort_values("budget_sec")
    ls = e3[e3.method == "Local search"].set_index("budget_frac").score
    n["tieChecks"] = str(int(mi.score_no_tiebreak.notna().sum()))
    n["jumpBudget"] = f"{mi[mi.score > half.loc['MILP', 'score'] + 1e-6].budget_sec.min():.0f}"
    n["flatBudget"] = f"{mi[mi.score >= mi.score.max() - 1e-9].budget_sec.min():.0f}"
    mi = mi.set_index("budget_frac")
    worse = mi.score - ls.reindex(mi.index)
    n["lsWorseBudgets"] = str(int((worse > 1e-9).sum()))
    n["lsBudgets"] = str(len(worse))
    n["lsMaxLoss"] = f3(worse.max())
    n["lsMaxLossFrac"] = pct(worse.idxmax(), 0)
    n["milpAtMaxLoss"] = f3(mi.score[worse.idxmax()])
    n["lsAtMaxLoss"] = f3(ls[worse.idxmax()])
    e9 = pd.read_csv(RES / "e9_structure.csv").set_index("key").value
    n["nMultiCat"] = str(int(float(e9["n_multi_category"])))
    n["nSingleCat"] = str(int(float(e9["n_rules"])) - int(float(e9["n_multi_category"])))
    n["maxRulesPerCat"] = str(int(float(e9["max_rules_per_category"])))
    n["enumScore"] = f3(float(e9["best_score"]))
    n["tieCost"] = f"{float(e9['cost codeql+spotbugs']):.0f}"
    n["tieScore"] = f3(float(e9["score codeql+spotbugs"]))
    n["lsEmptyFull"] = f3(float(e9["empty 1.0"]))
    n["lsGreedyFull"] = f3(float(e9["greedy 1.0"]))
    n["lsEmptyTen"] = f3(float(e9["empty 0.1"]))
    n["lsGreedyTen"] = f3(float(e9["greedy 0.1"]))
    gl = e4[(e4.method == "Local search") & (e4.budget_frac == 1.0)]
    n["genLsTest"] = f3(gl.test_score.mean())
    z = e2[(e2.method == "MILP eps-constraint") & (e2.fpr <= 1e-12)]
    n["zeroFprTPR"] = f3(z.tpr.max())
    runs = {t: pd.read_csv(f"data/raw/costs/{t}_runs.csv") for t in ("semgrep", "spotbugs", "codeql")}
    n["totalRuns"] = str(sum(len(d) for d in runs.values()))
    sb = runs["spotbugs"]
    n["spotbugsMeasured"] = str(int(sb[sb.kind == "full"].n_units.iloc[0]))
    n["spotbugsFullSec"] = f"{sb[sb.kind == 'full'].wall_sec.median():.0f}"
    n["spotbugsSoloMax"] = f"{sb[sb.kind == 'solo'].groupby('units').wall_sec.median().max():.0f}"
    cq_ = runs["codeql"]
    n["codeqlSoloMedian"] = f"{cq_[cq_.kind == 'solo'].groupby('units').wall_sec.median().median():.0f}"
    real = {c["id"]: c["real"] for c in inst["cases"]}
    safe = [sum(not real[c] for c in set().union(*(inst["fires"][r] for r, v in inst["rules"].items()
                                                     if v["tool"] == t))) for t in ("semgrep", "spotbugs", "codeql")]
    n["safeMin"], n["safeMax"] = str(min(safe)), str(max(safe))
    # E7b measured the configurations of an earlier E1 run; largest change of predicted time since then
    e7m = e7.groupby(["method", "budget_frac"], dropna=False).pred_sec.first()
    cur = e1.set_index(["method", "budget_frac"]).cost_sec
    n["eSevenDrift"] = f"{max(abs(v - cur[k]) for k, v in e7m.items() if k in cur.index):.1f}"
    import itertools
    import numpy as np
    from src.models.instance import load
    w = sorted(set(np.round(load().weight, 12)))
    md = min(abs(x - y) for x, y in itertools.combinations(w, 2))
    e, mant = f"{md:.1e}".split("e")
    n["minWeightDiff"] = f"${e}\\cdot 10^{{{int(mant)}}}$"
    n.update(e5_numbers())
    return n


def e5_numbers() -> dict[str, str]:
    n = {}
    e5 = pd.read_csv(RES / "e5_scalability.csv")
    g = e5[e5.method.isin(["Greedy", "Greedy+singleton", "Greedy+bundle"])]
    bg = g.groupby(["n_rules", "seed"]).objective.max()
    piv = e5.pivot_table(index=["n_rules", "seed"], columns="method", values="objective")
    n_opt = int(max(k for k, v in e5[(e5.method == "MILP") & (e5.mip_gap.fillna(1) < 1e-3)]
                             .groupby("n_rules").size().items() if v == 5))
    small = piv[piv.index.get_level_values(0) <= n_opt]
    d = (small["MILP"] - bg[small.index]).groupby(level=0).mean()
    n["optSolveMax"] = f"{e5[(e5.method == 'MILP') & (e5.n_rules <= n_opt)].runtime_sec.max():.0f}"
    n["milpOverGreedyMin"], n["milpOverGreedyMax"] = f"{100 * d.min():.0f}", f"{100 * d.max():.0f}"
    gap = e5.groupby(["method", "n_rules"]).gap_to_bound.mean()
    n["lsGapSmallMax"] = pct(max(gap["Local search", k] for k in (50, 100, 200) if k <= n_opt))
    for size, tag in ((1000, "Thousand"), (2000, "TwoK")):
        n[f"lsGap{tag}"] = pct(gap["Local search", size], 0)
        n[f"warmGap{tag}"] = pct(gap["MILP (greedy start)", size], 0)
        n[f"greedyGap{tag}"] = pct(gap["Greedy", size], 0)
        if ("MILP (local-search start)", size) in gap.index:
            n[f"lsStartGap{tag}"] = pct(gap["MILP (local-search start)", size], 0)
    n["lsMaxTime"] = f"{e5[e5.method == 'Local search'].runtime_sec.max():.1f}"
    big = piv[piv.index.get_level_values(0) >= 1000]
    n["lsBeatsCold"] = str(int((big["Local search"] > big["MILP"].fillna(-1) + 1e-9).sum()))
    n["bigInstances"] = str(len(big))
    if "MILP (local-search start)" in piv:
        imp = piv["MILP (local-search start)"] - piv["Local search"]
        n["lsStartImproves"] = str(int((imp[imp.index.get_level_values(0) >= 500] > 1e-6).sum()))
        n["lsStartBig"] = str(int((imp.index.get_level_values(0) >= 500).sum()))
    return n


def tab_main() -> str:
    e1 = pd.read_csv(RES / "e1_main.csv")
    name = {"MILP": "MILP (exact)", "Local search": "Local search", "Greedy": "Greedy",
            "Greedy+bundle": "Greedy+bundle", "B4 filter heuristic": "Filter heuristic (B4)"}
    lines = [r"\begin{tabular}{@{}l r r r r r@{}}", r"\toprule",
             r"Configuration & Score & TPR & FPR & Time (s) & Rules \\", r"\midrule",
             r"\multicolumn{6}{@{}l}{\emph{Default configurations (no optimization)}} \\"]
    b = e1[e1.budget_frac.isna()].set_index("method")
    for k, lab in [("B1 all rules", "All 46 rules, three tools (B1)"), ("B3 union of defaults", "Union of default sets (B3)"),
                   ("B2 CodeQL (security-extended)", "CodeQL, security-extended"),
                   ("B2 Semgrep (p/security-audit)", "Semgrep, p/security-audit"),
                   ("B2 SpotBugs+FindSecBugs", "SpotBugs + FindSecBugs"), ("B2 SpotBugs (core)", "SpotBugs, core only")]:
        r = b.loc[k]
        lines.append(f"{lab} & {f3(r.score)} & {f3(r.tpr)} & {f3(r.fpr)} & {r.cost_sec:.0f} & {int(r.n_rules)} \\\\")
    for frac in (1.0, 0.5, 0.25):
        d = e1[e1.budget_frac == frac].set_index("method")
        lp = d.loc["LP relaxation", "lp_value"]
        lines.append(r"\midrule")
        lines.append(f"\\multicolumn{{6}}{{@{{}}l}}{{\\emph{{Budget $B = {d.budget_sec.iloc[0]:.0f}$\\,s "
                     f"({frac:.0%} of all rules; LP bound {lp:.3f})}}}} \\\\".replace("%", "\\%"))
        best = d.loc[list(name)].score.max()
        for k, lab in name.items():
            r = d.loc[k]
            s = f3(r.score)
            s = f"\\textbf{{{s}}}" if r.score >= best - 1e-9 else s
            lines.append(f"{lab} & {s} & {f3(r.tpr)} & {f3(r.fpr)} & {r.cost_sec:.0f} & {int(r.n_rules)} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines)


def tab_cost() -> str:
    c = pd.read_csv("data/processed/cost_models.csv")
    e7 = pd.read_csv(RES / "e7b_real_runs.csv")
    models = ["M0 additive (solo)", "M1 fitted, no groups", "M2 fitted + engine groups"]
    lines = [r"\begin{tabular}{@{}l r r r@{}}", r"\toprule",
             r"Held-out MAPE & Semgrep & SpotBugs & CodeQL \\", r"\midrule"]
    lab = {"M0 additive (solo)": "M0: sum of solo runs", "M1 fitted, no groups": "M1: fitted, no engines",
           "M2 fitted + engine groups": "M2: fitted, with engines"}
    for m in models:
        v = c[c.model == m].set_index("tool").mape
        lines.append(f"{lab[m]} & " + " & ".join(pct(v[t], 1) for t in ("semgrep", "spotbugs", "codeql")) + r" \\")
    lines += [r"\midrule",
              f"\\multicolumn{{4}}{{@{{}}l}}{{Real runs of the selected configurations: MAPE {pct(e7.rel_err.abs().mean())}, "
              f"max {pct(e7.rel_err.abs().max())}}} \\\\", r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines)


def tab_instance() -> str:
    """Per tool: candidates, engines with their fixed charge, reported real / safe cases, full-run time."""
    inst = json.loads(Path("data/processed/instance.json").read_text())
    u = pd.read_csv("data/processed/units.csv")
    u = u[u.kept]
    real = {c["id"]: c["real"] for c in inst["cases"]}
    lines = [r"\begin{tabular}{@{}l r r r r r@{}}", r"\toprule",
             r"Tool & Rules & $a_t$ (s) & Engines $b_g$ (s) & Real & Safe \\", r"\midrule"]
    names = {"semgrep": "Semgrep", "spotbugs": "SpotBugs+FSB", "codeql": "CodeQL"}
    for t in ("semgrep", "spotbugs", "codeql"):
        rules = [r for r, v in inst["rules"].items() if v["tool"] == t]
        cases = set().union(*(inst["fires"][r] for r in rules))
        eng = ", ".join(f"{v['cost_sec']:.1f}" for g, v in sorted(inst["groups"].items()) if v["tool"] == t)
        lines.append(f"{names[t]} & {len(rules)} & {inst['tools'][t]['fixed_cost_sec']:.1f} & {eng} & "
                     f"{sum(real[c] for c in cases)} & {sum(not real[c] for c in cases)} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines)


def tab_selected() -> str:
    """The rules of the optimal selection at the full budget."""
    u = pd.read_csv("data/processed/units.csv")
    e1 = pd.read_csv(RES / "e1_main.csv")
    sel = e1[(e1.method == "MILP") & (e1.budget_frac == 1.0)].selected.iloc[0].split(";")
    d = u[u.unit.isin(sel)].sort_values(["tool", "categories"])
    lines = [r"\begin{tabular}{@{}l l r r r@{}}", r"\toprule",
             r"Rule & Category & Real & Safe & $c_r$ (s) \\"]
    last = None
    for r in d.itertuples():
        if r.tool != last:
            tool = {"codeql": "CodeQL", "semgrep": "Semgrep"}.get(r.tool, r.tool)
            lines += [r"\midrule", f"\\multicolumn{{5}}{{@{{}}l}}{{\\emph{{{tool}}}}} \\\\"]
            last = r.tool
        name = r.unit.replace("java.lang.security.audit.crypto.", "").replace("java/", "")
        name = name.replace("_", r"\_")
        lines.append(f"\\texttt{{{name}}} & {r.categories} & {r.tp} & {r.fp} & {r.cost_sec:.1f} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "tab_instance.tex").write_text("% generated by src/plots/tables.py\n" + tab_instance() + "\n")
    (OUT / "tab_selected.tex").write_text("% generated by src/plots/tables.py\n" + tab_selected() + "\n")
    nums = numbers()
    (OUT / "numbers.tex").write_text("% generated by src/plots/tables.py -- do not edit\n" +
                                     "\n".join(f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in nums.items()) + "\n")
    (OUT / "tab_main.tex").write_text("% generated by src/plots/tables.py\n" + tab_main() + "\n")
    (OUT / "tab_cost.tex").write_text("% generated by src/plots/tables.py\n" + tab_cost() + "\n")
    for k, v in nums.items():
        print(f"{k:18s} {v}")


if __name__ == "__main__":
    main()
