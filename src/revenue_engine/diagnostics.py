from __future__ import annotations

from pathlib import Path
import json
import numpy as np
import pandas as pd


def _snapshot_error_metrics(df: pd.DataFrame, pred_col: str, actual_col: str) -> dict:
    actual = df.groupby("snapshot_date")[actual_col].sum()
    pred = df.groupby("snapshot_date")[pred_col].sum().reindex(actual.index, fill_value=0.0)
    err = (pred - actual).to_numpy(float)
    return {
        "model": pred_col,
        "mae": float(np.mean(np.abs(err))),
        "bias": float(np.mean(err)),
        "error_sd": float(np.std(err, ddof=1)),
        "rmse": float(np.sqrt(np.mean(err**2))),
        "underforecast_fraction": float(np.mean(err < 0)),
        "overforecast_fraction": float(np.mean(err > 0)),
    }


def run(root: str | Path = ".", horizon_days: int = 60) -> dict:
    root = Path(root).resolve()
    results = root / "results"
    pred_path = results / f"mvp_test_predictions_{horizon_days}d.csv"
    boot_path = results / f"mvp_bootstrap_probability_{horizon_days}d.csv"
    if not pred_path.exists():
        raise FileNotFoundError(f"Missing {pred_path}; run the MVP pipeline first")
    if not boot_path.exists():
        raise FileNotFoundError(f"Missing {boot_path}; run the MVP bootstrap first")

    df = pd.read_csv(pred_path, parse_dates=["snapshot_date"])
    boot = pd.read_csv(boot_path)
    H = horizon_days
    ycol = f"won_within_{H}"
    actual_col = f"realized_revenue_{H}"
    const_actual_col = f"realized_revenue_const_amount_{H}"

    # A. Clustered-bootstrap probability-score difference.
    prob_boot = []
    for metric in ["brier", "logloss"]:
        delta = boot[f"candidate_{metric}"] - boot[f"baseline5_{metric}"]
        prob_boot.append({
            "metric": metric,
            "delta_definition": "candidate - baseline5; negative favors candidate",
            "mean_delta": float(delta.mean()),
            "median_delta": float(delta.median()),
            "p2_5": float(np.quantile(delta, 0.025)),
            "p97_5": float(np.quantile(delta, 0.975)),
            "fraction_candidate_better": float(np.mean(delta < 0)),
        })
    prob_boot_df = pd.DataFrame(prob_boot)
    prob_boot_df.to_csv(results / f"mvp_probability_bootstrap_deltas_{H}d.csv", index=False)

    # B. Bias vs dispersion of weekly aggregate revenue errors.
    models = [
        "baseline_3_hist_stage_revenue",
        "baseline_5_stage_age_logit_revenue",
        "candidate_logit_calibrated_revenue",
    ]
    err_df = pd.DataFrame([_snapshot_error_metrics(df, m, actual_col) for m in models])
    err_df.to_csv(results / f"mvp_error_decomposition_{H}d.csv", index=False)

    # C. Deal-size concentration and amount-band diagnostics.
    df = df.copy()
    df["amount_band"] = pd.qcut(
        df["amount"], 4,
        labels=["Q1_smallest", "Q2", "Q3", "Q4_largest"],
        duplicates="drop",
    )
    band_rows = []
    for band, g in df.groupby("amount_band", observed=True):
        row = {
            "amount_band": str(band),
            "n_rows": int(len(g)),
            "mean_amount": float(g["amount"].mean()),
            "win_rate": float(g[ycol].mean()),
        }
        for name, pcol in [
            ("baseline5", "baseline_5_stage_age_logit_prob"),
            ("candidate", "candidate_logit_calibrated_prob"),
        ]:
            p = g[pcol].to_numpy(float)
            y = g[ycol].to_numpy(float)
            row[f"{name}_brier"] = float(np.mean((p-y)**2))
        for m in models:
            met = _snapshot_error_metrics(g, m, actual_col)
            row[f"{m}_mae"] = met["mae"]
            row[f"{m}_bias"] = met["bias"]
        band_rows.append(row)
    bands = pd.DataFrame(band_rows)
    bands.to_csv(results / f"mvp_amount_band_metrics_{H}d.csv", index=False)

    # Revenue-weighted probability scoring.
    weights = df["amount"].to_numpy(float)
    y = df[ycol].to_numpy(float)
    weighted_brier = {}
    for name, pcol in [
        ("baseline5", "baseline_5_stage_age_logit_prob"),
        ("candidate", "candidate_logit_calibrated_prob"),
    ]:
        p = df[pcol].to_numpy(float)
        weighted_brier[name] = float(np.average((p-y)**2, weights=weights))

    # Concentration of unique won-deal revenue (avoid repeated snapshot counting).
    won = df[df[ycol].eq(1)]
    rev_by_opp = won.groupby("opportunity_id")[actual_col].max().sort_values(ascending=False)
    concentration = {}
    if len(rev_by_opp):
        total = float(rev_by_opp.sum())
        for frac in [0.01, 0.05, 0.10, 0.20]:
            k = max(1, int(np.ceil(len(rev_by_opp) * frac)))
            concentration[f"top_{int(frac*100)}pct_share"] = float(rev_by_opp.iloc[:k].sum()/total)
        concentration.update({
            "n_unique_won_deals": int(len(rev_by_opp)),
            "won_amount_p50": float(rev_by_opp.quantile(0.50)),
            "won_amount_p90": float(rev_by_opp.quantile(0.90)),
            "won_amount_p95": float(rev_by_opp.quantile(0.95)),
            "won_amount_p99": float(rev_by_opp.quantile(0.99)),
            "won_amount_max": float(rev_by_opp.max()),
        })

    # D. Constant-amount sensitivity from already generated forecast rows.
    const_rows = []
    for m in models:
        main = _snapshot_error_metrics(df, m, actual_col)
        const = _snapshot_error_metrics(df, m, const_actual_col)
        const_rows.append({
            "model": m,
            "main_mae": main["mae"],
            "constant_amount_mae": const["mae"],
            "mae_change_when_amounts_frozen": const["mae"] - main["mae"],
            "main_bias": main["bias"],
            "constant_amount_bias": const["bias"],
        })
    const_df = pd.DataFrame(const_rows)
    const_df.to_csv(results / f"mvp_constant_amount_diagnostic_{H}d.csv", index=False)

    summary = {
        "horizon_days": H,
        "all_results_are_on_synthetic_data": True,
        "probability_bootstrap": prob_boot,
        "revenue_error_decomposition": err_df.to_dict(orient="records"),
        "revenue_weighted_brier": weighted_brier,
        "won_revenue_concentration": concentration,
        "constant_amount_sensitivity": const_df.to_dict(orient="records"),
        "interpretation_guardrail": (
            "Do not claim the candidate has better probability predictions unless the paired clustered "
            "bootstrap interval for the score difference excludes zero in the favorable direction."
        ),
    }
    with (results / f"mvp_diagnostics_summary_{H}d.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    return summary


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    p.add_argument("--horizon", type=int, default=60)
    args = p.parse_args()
    out = run(args.root, args.horizon)
    print(json.dumps(out, indent=2))
