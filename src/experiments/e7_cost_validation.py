"""E7 cost-model validation (PROJECT_SPEC §6).

(a) test error of the cost models M0/M1/M2 on the held-out random subsets (from the data stage);
(b) run the configurations chosen in E1 and the baselines for real (k = 3) and compare the real
    scan time with the predicted cost. Real time = Σ over used tools of the measured run time, plus the
    median CodeQL database time from the cost measurements when CodeQL is used;
(c) detection model: score predicted from fires() (full-run attribution + prerequisites) vs the findings
    each measured configuration really produced; the naive "union of solo runs" model for comparison.
(b) runs the tools and takes about an hour; `--skip-runs` does (a) and (c) only.
"""
import argparse
import tempfile
from pathlib import Path

import pandas as pd

from src.data import runner
from src.data.cost_model import load_runs

from .common import RESULTS, instance, save

K = 3
RUN = {"semgrep": runner.run_semgrep, "spotbugs": runner.run_spotbugs, "codeql": runner.run_codeql}


def part_a():
    p = pd.read_csv("data/processed/cost_predictions.csv")
    p["abs_rel_err"] = p.rel_err.abs()
    summ = p.groupby(["tool", "model"]).agg(mape=("abs_rel_err", "mean"), max_ape=("abs_rel_err", "max"),
                                             bias=("rel_err", "mean"), n=("run_id", "count")).reset_index()
    save(summ, "e7a_cost_models.csv")
    print(summ.round(3).to_string(index=False))


def part_c():
    """Detection model vs the findings each measured configuration really produced."""
    a = pd.read_csv("data/processed/detection_check.csv")
    a["model_exact"] = (a.model_only == 0) & (a.actual_only_model == 0)
    a["solo_exact"] = (a.solo_only == 0) & (a.actual_only_solo == 0)
    summ = a.groupby("tool").agg(
        runs=("run_id", "count"), model_exact=("model_exact", "sum"), solo_union_exact=("solo_exact", "sum"),
        max_abs_score_err_model=("score_err_model", lambda s: s.abs().max()),
        max_abs_score_err_solo_union=("score_err_solo_union", lambda s: s.abs().max()),
    ).reset_index()
    save(summ, "e7c_detection_model.csv")
    print(summ.to_string(index=False))


def part_b():
    inst = instance()
    e1 = pd.read_csv(RESULTS / "e1_main.csv")
    e1 = e1[~e1.method.isin(["LP relaxation"])].drop_duplicates(["selected"])
    db = load_runs("codeql").query("kind == 'database'").wall_sec.median()
    tool_of = {r: inst.tools[inst.rule_tool[k]] for k, r in enumerate(inst.rules)}
    out = RESULTS / "e7b_real_runs.csv"
    rows = pd.read_csv(out).to_dict("records") if out.exists() else []  # resume: keep finished runs
    done = {(r["method"], str(r["budget_frac"]), r["rep"]) for r in rows}
    tmp = Path(tempfile.mkdtemp(prefix="e7-"))
    runner.codeql_create_db(tmp / "db")
    for cfg in e1.itertuples():
        sel = [s for s in str(cfg.selected).split(";") if s and s != "nan"]
        by_tool = {}
        for s in sel:
            by_tool.setdefault(tool_of[s], []).append(s)
        for rep in range(K):
            if (cfg.method, str(cfg.budget_frac), rep) in done:
                continue
            real = 0.0
            for tool, units in by_tool.items():
                wall, _ = RUN[tool](units, tmp / f"{tool}-{rep}")
                real += wall + (db if tool == "codeql" else 0.0)
            rows.append({"method": cfg.method, "budget_frac": cfg.budget_frac, "rep": rep,
                         "n_rules": len(sel), "tools": cfg.tools, "pred_sec": cfg.cost_sec, "real_sec": real})
            print(f"{cfg.method} {cfg.budget_frac}: pred {cfg.cost_sec:.1f}s real {real:.1f}s", flush=True)
            df = pd.DataFrame(rows)
            df["rel_err"] = (df.pred_sec - df.real_sec) / df.real_sec
            save(df, "e7b_real_runs.csv")  # after every run, so an interrupted E7b can resume


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-runs", action="store_true")
    a = ap.parse_args()
    part_a()
    part_c()
    if not a.skip_runs:
        part_b()


if __name__ == "__main__":
    main()
