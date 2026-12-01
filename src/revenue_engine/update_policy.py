from __future__ import annotations

from pathlib import Path
import json
import numpy as np
import pandas as pd

from .mvp import _model, _platt_fit, _platt_apply, _aggregate_metrics


def _load_summary(root: Path) -> dict:
    with (root / "results" / "mvp_summary.json").open("r", encoding="utf-8") as f:
        return json.load(f)


def run(root: str | Path = ".", horizon_days: int = 60, calibration_dates: int = 13, config_path: str | Path | None = None) -> dict:
    root = Path(root).resolve()
    results = root / "results"
    snaps = pd.read_csv(results / f"mvp_snapshots_{horizon_days}d.csv", parse_dates=["snapshot_date"])
    summary = _load_summary(root)
    H = horizon_days
    ycol = f"won_within_{H}"
    actual_col = f"realized_revenue_{H}"
    inwin = f"close_date_in_window_{H}"

    # Fixed hyperparameters selected in the original development process.
    b5_C = float(summary["baseline_5_C"])
    candidate_C = float(summary["candidate_C"])

    # Business-policy weights are fixed, not learned during expansion.
    import yaml
    if config_path is None:
        manifest = json.loads((results / "stage1_manifest.json").read_text())
        # Persisted manifests may contain absolute paths from another computer.
        # Only use the config basename inside this checked-out repository.
        config_file = root / "config" / Path(manifest["config"]).name
    else:
        config_file = (root / config_path).resolve()
    if not config_file.exists():
        raise FileNotFoundError(f"Update-policy config not found: {config_file}")
    cfg = yaml.safe_load(config_file.read_text())
    if int(cfg["evaluation"]["horizon_days"]) != H:
        raise RuntimeError("Update policy horizon does not match config")
    stage_w = cfg["evaluation"]["stage_weights"]
    fc_w = cfg["evaluation"]["forecast_category_weights"]

    b5_cat = ["stage"]
    b5_num = ["stage_age_days"]
    cat = ["stage", "product", "segment", "region", "rep_team"]
    num = [
        "stage_age_days", "opportunity_age_days", "log_amount", "days_since_last_activity",
        "meetings_30d", "emails_30d", "calls_30d", "stage_changes", "stage_regressions",
        "close_date_revisions", "amount_revisions",
    ]

    test_dates = sorted(pd.to_datetime(snaps.loc[snaps.era.eq("test"), "snapshot_date"].unique()))
    predictions = []
    fit_manifest = []

    for forecast_date in test_dates:
        # Only rows whose H-day outcome is knowable by the forecast date are eligible.
        maturity_cutoff = forecast_date - pd.Timedelta(days=H)
        hist = snaps[snaps.snapshot_date <= maturity_cutoff].copy()
        current = snaps[(snaps.era.eq("test")) & (snaps.snapshot_date.eq(forecast_date))].copy()
        if hist.empty or current.empty:
            continue

        hist_dates = sorted(pd.to_datetime(hist.snapshot_date.unique()))
        if len(hist_dates) <= calibration_dates + 2:
            raise RuntimeError("Insufficient matured history for expanding-window calibration")
        cal_dates = set(hist_dates[-calibration_dates:])
        fit_df = hist[~hist.snapshot_date.isin(cal_dates)].copy()
        cal_df = hist[hist.snapshot_date.isin(cal_dates)].copy()

        # Horizon-specific stage-rate baseline uses all matured information available at that date.
        global_rate = float(hist[ycol].mean())
        stage_rates = hist.groupby("stage")[ycol].mean().to_dict()

        # Fitted methods use a chronological fit/calibration split within the same matured history.
        b5 = _model(b5_cat, b5_num, b5_C).fit(fit_df[b5_cat+b5_num], fit_df[ycol])
        b5_cal = _platt_fit(b5.predict_proba(cal_df[b5_cat+b5_num])[:, 1], cal_df[ycol].to_numpy())

        candidate = _model(cat, num, candidate_C).fit(fit_df[cat+num], fit_df[ycol])
        cand_cal = _platt_fit(candidate.predict_proba(cal_df[cat+num])[:, 1], cal_df[ycol].to_numpy())

        d = current.copy()
        amount = d.amount.astype(float)
        d["baseline_1_raw_inwindow_revenue"] = np.where(d[inwin], amount, 0.0)
        d["baseline_2_stage_weighted_revenue"] = np.where(d[inwin], amount*d.stage.map(stage_w).fillna(0.0), 0.0)
        d["baseline_3_hist_stage_revenue"] = amount*d.stage.map(stage_rates).fillna(global_rate)
        d["baseline_4_forecast_category_revenue"] = np.where(d[inwin], amount*d.forecast_category.map(fc_w).fillna(0.0), 0.0)

        p5 = _platt_apply(b5_cal, b5.predict_proba(d[b5_cat+b5_num])[:, 1])
        pc = _platt_apply(cand_cal, candidate.predict_proba(d[cat+num])[:, 1])
        d["baseline_5_stage_age_logit_prob"] = p5
        d["candidate_logit_calibrated_prob"] = pc
        d["baseline_5_stage_age_logit_revenue"] = amount*p5
        d["candidate_logit_calibrated_revenue"] = amount*pc
        predictions.append(d)

        fit_manifest.append({
            "forecast_date": str(pd.Timestamp(forecast_date).date()),
            "maturity_cutoff": str(pd.Timestamp(maturity_cutoff).date()),
            "fit_rows": int(len(fit_df)),
            "calibration_rows": int(len(cal_df)),
            "fit_snapshot_dates": int(fit_df.snapshot_date.nunique()),
            "calibration_snapshot_dates": int(cal_df.snapshot_date.nunique()),
        })

    out = pd.concat(predictions, ignore_index=True)
    revenue_cols = [
        "baseline_1_raw_inwindow_revenue",
        "baseline_2_stage_weighted_revenue",
        "baseline_3_hist_stage_revenue",
        "baseline_4_forecast_category_revenue",
        "baseline_5_stage_age_logit_revenue",
        "candidate_logit_calibrated_revenue",
    ]
    metrics = _aggregate_metrics(out, revenue_cols, actual_col)
    metrics.to_csv(results / f"expanding_revenue_metrics_{H}d.csv", index=False)
    out.to_csv(results / f"expanding_test_predictions_{H}d.csv", index=False)
    pd.DataFrame(fit_manifest).to_csv(results / f"expanding_fit_manifest_{H}d.csv", index=False)

    frozen = pd.read_csv(results / f"mvp_revenue_metrics_{H}d.csv")
    comparison = frozen[["model", "revenue_mae", "forecast_bias"]].merge(
        metrics[["model", "revenue_mae", "forecast_bias"]], on="model", suffixes=("_frozen", "_expanding")
    )
    comparison["mae_change_expanding_minus_frozen"] = comparison.revenue_mae_expanding - comparison.revenue_mae_frozen
    comparison["bias_change_expanding_minus_frozen"] = comparison.forecast_bias_expanding - comparison.forecast_bias_frozen
    comparison.to_csv(results / f"update_policy_comparison_{H}d.csv", index=False)

    result = {
        "horizon_days": H,
        "config_used": str(config_file),
        "calibration_snapshot_dates_per_refit": calibration_dates,
        "n_test_dates": int(out.snapshot_date.nunique()),
        "expanding_metrics": metrics.to_dict(orient="records"),
        "comparison": comparison.to_dict(orient="records"),
        "note": "All numerical results are on synthetic data. Hyperparameters remain fixed; only model fits/calibration and historical stage rates update using matured history.",
    }
    with (results / f"update_policy_summary_{H}d.json").open("w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    return result


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    p.add_argument("--horizon", type=int, default=60)
    p.add_argument("--calibration-dates", type=int, default=13)
    p.add_argument("--config", default=None)
    a = p.parse_args()
    print(json.dumps(run(a.root, a.horizon, a.calibration_dates, a.config), indent=2))
