"""Independent real-world Olist marketing-qualified-lead conversion validation.

This is NOT B2B contract revenue forecasting. The only observed outcome is a
recorded Olist seller signup ('won_date'). Nonmatching leads are *not* assumed
Closed Lost; labels mean 'no recorded win in the next H days'.

Only variables observed at first contact are used for prediction.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder


REQUIRED_MQL = {"mql_id", "first_contact_date", "landing_page_id", "origin"}
REQUIRED_DEALS = {"mql_id", "won_date"}
HORIZON = 60


def prepare_olist(mql_path: Path, deals_path: Path, observation_end: str) -> tuple[pd.DataFrame, dict]:
    """Join real MQL leads with recorded wins and construct mature 60-day labels."""
    mql = pd.read_csv(mql_path, dtype={"mql_id": str, "origin": str, "landing_page_id": str})
    deals = pd.read_csv(deals_path, dtype={"mql_id": str})
    missing_mql, missing_deals = REQUIRED_MQL - set(mql), REQUIRED_DEALS - set(deals)
    if missing_mql or missing_deals:
        raise ValueError(f"Missing CSV fields: MQL={missing_mql}, deals={missing_deals}")
    if mql.mql_id.isna().any() or mql.mql_id.duplicated().any():
        raise ValueError("MQL keys must be complete and unique")
    mql["first_contact_date"] = pd.to_datetime(mql.first_contact_date, errors="raise").dt.normalize()
    deals["won_date"] = pd.to_datetime(deals.won_date, errors="coerce").dt.normalize()
    if deals.won_date.isna().any():
        raise ValueError("Recorded deal row with missing or unparseable won_date")
    if (~deals.mql_id.isin(mql.mql_id)).any():
        raise ValueError("Closed deals not represented in MQLs")
    if deals.duplicated(subset=["mql_id"]).any():
        # Count a lead once, on the first recorded win.
        deals = deals.sort_values("won_date").drop_duplicates("mql_id", keep="first")
    d = mql.merge(deals[["mql_id", "won_date"]], on="mql_id", how="left", validate="one_to_one")
    observation_end_ts = pd.Timestamp(observation_end).normalize()
    if observation_end_ts < d.first_contact_date.min() + pd.Timedelta(days=HORIZON):
        raise ValueError("Observation end is earlier than first label maturity")
    d["label_mature_date"] = d.first_contact_date + pd.Timedelta(days=HORIZON)
    d = d.loc[d.label_mature_date <= observation_end_ts].copy()
    # A recorded win before first contact is a source inconsistency; remove that
    # row from both learning and evaluation rather than assigning it a label.
    invalid_win_dates = d.won_date.notna() & (d.won_date < d.first_contact_date)
    invalid = int(invalid_win_dates.sum())
    d = d.loc[~invalid_win_dates].copy()
    within = d.won_date.notna() & (d.won_date <= d.label_mature_date)
    d["recorded_win_within_60d"] = within.astype(int)
    d["origin"] = d.origin.fillna("__missing__")
    d["weekday"] = d.first_contact_date.dt.dayofweek.astype(str)
    # Dates here are only used for chronology and as-of tests, not as target data.
    stats = {
        "raw_mql": len(mql),
        "raw_closed_deals": len(deals),
        "invalid_win_before_contact_removed": invalid,
        "eligible_full_horizon_rows": len(d),
        "observation_end_assumed": observation_end,
        "warning": "This date is an analyst-specified proxy; lack of a win record does not prove Closed Lost or full source completeness.",
    }
    return d, stats


def split_olist(d: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Point-in-time-safe demonstration: train Jan, calibrate Feb, test May 2018.

    At first May test score date, Jan and Feb cohorts have completed 60-day
    follow-up. The March and April cohorts are excluded rather than backfilled.
    """
    groups = {
        "train": ("2018-01-01", "2018-02-01"),
        "calibration": ("2018-02-01", "2018-03-01"),
        "test": ("2018-05-01", "2018-06-01"),
    }
    out = {k: d.loc[(d.first_contact_date >= pd.Timestamp(a)) &
                      (d.first_contact_date < pd.Timestamp(b))].copy()
           for k, (a, b) in groups.items()}
    # At May 1, all January and February labels are mature, and all May test
    # rows were first observed May 1 or later. No March/April labels can leak.
    scoring_start = pd.Timestamp("2018-05-01")
    for k in ["train", "calibration"]:
        if len(out[k]) and out[k].label_mature_date.max() > scoring_start:
            raise ValueError(f"{k} labels were not yet mature at test start")
    if any(out[k].empty for k in groups):
        raise ValueError("Insufficient cohort coverage for Jan/Feb/May 2018")
    if len(set(out['train'].mql_id) & set(out['test'].mql_id)):
        raise ValueError("Lead present in train and test")
    return out


def _metrics(y: np.ndarray, p: np.ndarray) -> dict:
    p = np.clip(np.asarray(p, dtype=float), 1e-7, 1 - 1e-7)
    d = {"brier": float(brier_score_loss(y, p)),
         "log_loss": float(log_loss(y, p, labels=[0, 1])),
         "mean_predicted": float(p.mean()),
         "observed_fraction": float(y.mean())}
    if len(np.unique(y)) == 2:
        d["average_precision"] = float(average_precision_score(y, p))
        d["roc_auc"] = float(roc_auc_score(y, p))
    return d


def fit_and_evaluate(parts: dict[str, pd.DataFrame], seed: int = 2027,
                     bootstrap: int = 500) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    train, val, test = (parts[k] for k in ["train", "calibration", "test"])
    target = "recorded_win_within_60d"
    ytrain, yval, ytest = [x[target].to_numpy(dtype=int) for x in (train, val, test)]
    if ytrain.sum() < 10 or yval.sum() < 10:
        raise ValueError("Not enough positive leads for stable model/calibration")
    global_rate = float(ytrain.mean())
    p_global = np.repeat(global_rate, len(test))
    # Smoothed, historical 60-day conversion by origin, using train only.
    rates = train.groupby("origin")[target].agg(["sum", "count"])
    alpha = 30.0
    p_origin = test.origin.map(((rates["sum"] + alpha * global_rate) /
                                 (rates["count"] + alpha))).fillna(global_rate).to_numpy()
    observed_features = ["origin", "weekday"]
    model = Pipeline([
        ("encode", ColumnTransformer([
            ("categorical", OneHotEncoder(handle_unknown="ignore"), observed_features)
        ])),
        ("logistic", LogisticRegression(C=1.0, max_iter=400, random_state=seed)),
    ])
    model.fit(train[observed_features], ytrain)
    raw_val = np.clip(model.predict_proba(val[observed_features])[:, 1], 1e-6, 1-1e-6)
    raw_test = np.clip(model.predict_proba(test[observed_features])[:, 1], 1e-6, 1-1e-6)
    # Calibrator fits only Feb leads. Raw predictions remain from Jan-only fit.
    cal = LogisticRegression(C=1e6, max_iter=400, random_state=seed)
    cal.fit(np.log(raw_val / (1 - raw_val)).reshape(-1, 1), yval)
    p_cal = cal.predict_proba(np.log(raw_test / (1-raw_test)).reshape(-1, 1))[:, 1]
    preds = test[["mql_id", "first_contact_date", "origin", target]].copy()
    preds["baseline_historical_prevalence"] = p_global
    preds["baseline_origin_smoothed"] = p_origin
    preds["logistic_raw"] = raw_test
    preds["logistic_calibrated"] = p_cal
    columns = ["baseline_historical_prevalence", "baseline_origin_smoothed", "logistic_raw", "logistic_calibrated"]
    scores = pd.DataFrame([{"model": c, **_metrics(ytest, preds[c].to_numpy())} for c in columns])
    rng = np.random.default_rng(seed)
    base = preds["baseline_historical_prevalence"].to_numpy()
    ci = {}
    for candidate in columns[1:]:
        prob = preds[candidate].to_numpy()
        deltas = []
        for _ in range(bootstrap):
            ix = rng.integers(0, len(ytest), len(ytest))
            deltas.append(np.mean((ytest[ix]-prob[ix])**2 - (ytest[ix]-base[ix])**2))
        ci[candidate] = {
            "paired_brier_delta_vs_prevalence": float(np.mean((ytest-prob)**2 - (ytest-base)**2)),
            "95pct_lead_bootstrap_CI": np.quantile(deltas, [0.025, .975]).tolist()
        }
    meta = {"training_cohort": "Jan 2018", "calibration_cohort": "Feb 2018",
            "untouched_test_cohort": "May 2018", "outcome": "recorded seller win within 60 days",
            "currency": None, "counts": {k: int(len(v)) for k,v in parts.items()},
            "recorded_wins": {k: int(v[target].sum()) for k,v in parts.items()},
            "paired_brier_CIs": ci, "observed_features": observed_features,
            "unobserved_target_warning": "Missing closed-deal record != Closed Lost; dataset follow-up completeness is not independently verified."}
    return preds, scores, meta


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mql", type=Path, required=True)
    ap.add_argument("--deals", type=Path, required=True)
    ap.add_argument("--observation-end", required=True, help="Assumed latest complete reporting date, not proof of source completeness")
    ap.add_argument("--out", type=Path, default=Path("results/real_validation"))
    ap.add_argument("--bootstrap", type=int, default=500)
    a = ap.parse_args()
    data, quality = prepare_olist(a.mql, a.deals, a.observation_end)
    groups = split_olist(data)
    preds, metrics, meta = fit_and_evaluate(groups, bootstrap=a.bootstrap)
    a.out.mkdir(parents=True, exist_ok=True)
    preds.to_csv(a.out / "olist_test_predictions.csv", index=False)
    metrics.to_csv(a.out / "olist_test_metrics.csv", index=False)
    (a.out / "olist_manifest.json").write_text(json.dumps({"quality": quality, "design": meta}, indent=2))
    print(metrics.round(5).to_string(index=False))
    print(f"Wrote independent Olist study to {a.out}")

if __name__ == "__main__":
    main()
