"""Independent-simulator benchmark experiments for a 60-day synthetic CRM target.

The *observable* benchmark uses CRM-visible columns only. The *privileged*
benchmark additionally sees hidden DGP variables, but is NOT an exact oracle:
it is a fitted predictor with finite training data and an incomplete representation
of the simulator's path-dependent latent state.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import brier_score_loss, log_loss
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder

from .simulate import generate, clean_for_model
from .snapshots import build_snapshots, leakage_errors
from .mvp import _aggregate_metrics, _bootstrap_deals, _platt_fit, _platt_apply

OBS_CAT = ["stage", "product", "segment", "region", "rep_team", "forecast_category", "industry"]
OBS_NUM = ["stage_age_days", "opportunity_age_days", "log_amount",
           "days_since_last_activity", "meetings_30d", "emails_30d", "calls_30d",
           "stage_changes", "stage_regressions", "close_date_revisions", "amount_revisions",
           "rep_capacity", "activities_30d"]
HIDDEN = ["hidden_intent", "hidden_budget_quality", "hidden_procurement_friction",
          "hidden_rep_skill", "hidden_rep_optimism", "hidden_logging_propensity"]


def model(extra_hidden: bool, *, max_iter: int = 200, random_state: int = 108) -> Pipeline:
    cat = OBS_CAT
    num = OBS_NUM + (HIDDEN if extra_hidden else [])
    pre = ColumnTransformer([
        ("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1,
                               encoded_missing_value=-1), cat),
        ("num", "passthrough", num),
    ], sparse_threshold=0.0)
    estimator = HistGradientBoostingClassifier(
        loss="log_loss", learning_rate=0.06, max_iter=max_iter,
        max_leaf_nodes=31, min_samples_leaf=100,
        l2_regularization=2.0, early_stopping=False,
        categorical_features=list(range(len(cat))), random_state=random_state,
    )
    return Pipeline([("pre", pre), ("predictor", estimator)])


def _features(d: pd.DataFrame, hidden: bool) -> pd.DataFrame:
    cols = OBS_CAT + OBS_NUM + (HIDDEN if hidden else [])
    missing = [c for c in cols if c not in d]
    if missing:
        raise ValueError("Missing benchmark feature(s): " + ", ".join(missing))
    return d[cols]


def _donor_dataset(cfg: dict, *, seed: int, n_opportunities: int, horizon: int) -> pd.DataFrame:
    local = yaml.safe_load(yaml.safe_dump(cfg))
    local["seed"] = int(seed)
    local["simulation"]["n_opportunities"] = int(n_opportunities)
    # Preserve the same stable DGP as the target; donors are independent universes.
    local["simulation"]["regime_shift_enabled"] = False
    result = generate(local)
    s = build_snapshots(clean_for_model(result), local, horizon)
    errors = leakage_errors(s, horizon)
    if errors:
        raise RuntimeError(f"Donor seed {seed}: " + "; ".join(errors))
    # Only hidden, static DGP variables are introduced into privileged evaluation.
    hidden = result.ground_truth[["opportunity_id"] + HIDDEN]
    s = s.merge(hidden, on="opportunity_id", how="left", validate="many_to_one")
    if s[HIDDEN].isna().any().any():
        raise RuntimeError(f"Missing hidden state for donor seed {seed}")
    s["donor_seed"] = int(seed)
    return s


def run(root: str | Path, *, n_donor_seeds: int=20, donor_opportunities: int=2000,
        first_seed: int=31001, horizon: int=60, max_iter: int=200,
        n_boot: int=250) -> dict:
    root = Path(root).resolve()
    cfg = yaml.safe_load((root / "config" / "scale20k.yaml").read_text())
    if int(cfg["evaluation"]["horizon_days"]) != horizon:
        raise ValueError("Benchmark horizon must match target configuration")
    test_start = pd.Timestamp(cfg["evaluation"]["test_start"])
    calibration_end = pd.Timestamp(cfg["evaluation"]["calibration_end"])
    assert calibration_end + pd.Timedelta(days=horizon) < test_start, "Donor calibration not matured at target test start"
    target = pd.read_csv(root / "results" / f"mvp_snapshots_{horizon}d.csv", parse_dates=["snapshot_date"])
    target = target[target.era.eq("test")].copy()
    # Read target hidden state only in the privileged benchmark branch.
    truth = pd.read_csv(root / "data" / "bronze" / "ground_truth.csv",
                        usecols=["opportunity_id"] + HIDDEN)
    target_privileged = target.merge(truth, on="opportunity_id", how="left", validate="many_to_one")
    if target_privileged[HIDDEN].isna().any().any():
        raise RuntimeError("Missing privileged target variables")

    donor_train=[]; donor_cal=[]; donor_manifest=[]
    for j in range(n_donor_seeds):
        seed=first_seed+j
        d=_donor_dataset(cfg,seed=seed,n_opportunities=donor_opportunities,horizon=horizon)
        donor_train.append(d[d.era.isin(["train", "validation"])])
        donor_cal.append(d[d.era.eq("calibration")])
        donor_manifest.append({"seed":seed,"n_opportunities":donor_opportunities,
                               "train_rows":int(d.era.isin(["train", "validation"]).sum()),
                               "calibration_rows":int(d.era.eq("calibration").sum())})
    train = pd.concat(donor_train, ignore_index=True)
    cal = pd.concat(donor_cal, ignore_index=True)
    y=f"won_within_{horizon}"; rev=f"realized_revenue_{horizon}"
    if train[y].nunique()<2 or cal[y].nunique()<2:
        raise RuntimeError("Donor training or calibration lacks both outcome classes")

    results = target_privileged[["opportunity_id", "snapshot_date", "amount", y, rev]].copy()
    records=[]
    for name,priv in [("observable_large_sample", False),("hidden_enriched_proxy", True)]:
        m=model(priv,max_iter=max_iter)
        m.fit(_features(train,priv),train[y])
        cp=m.predict_proba(_features(cal,priv))[:,1]
        calibrator=_platt_fit(cp,cal[y].to_numpy())
        tp=m.predict_proba(_features(target_privileged,priv))[:,1]
        p=_platt_apply(calibrator,tp)
        results[f"{name}_prob"]=p
        results[f"{name}_revenue"]=p*results.amount.to_numpy(float)
        records.append({"model":name,"brier":float(brier_score_loss(results[y],p)),
                        "log_loss":float(log_loss(results[y],p)),
                        "train_rows":int(len(train)),"cal_rows":int(len(cal))})

    # Compare on the SAME target weekly snapshots as the frozen 20k checkpoint.
    cols=["observable_large_sample_revenue", "hidden_enriched_proxy_revenue"]
    aggregate=_aggregate_metrics(results,cols,rev)
    base=pd.read_csv(root/"results"/f"mvp_revenue_metrics_{horizon}d.csv")
    for c in ["baseline_3_hist_stage_revenue", "baseline_5_stage_age_logit_revenue", "candidate_logit_calibrated_revenue"]:
        original=base[base.model.eq(c)].iloc[0]
        aggregate.loc[len(aggregate)]={k:original[k] for k in aggregate.columns}

    # Collect matched target predictions without using hidden variables as baseline inputs.
    existing=pd.read_csv(root/"results"/f"mvp_test_predictions_{horizon}d.csv",usecols=["opportunity_id","snapshot_date","baseline_3_hist_stage_revenue","candidate_logit_calibrated_revenue"])
    existing["snapshot_date"]=pd.to_datetime(existing["snapshot_date"])
    results=results.merge(existing,on=["opportunity_id","snapshot_date"],how="left",validate="one_to_one")
    if results[["baseline_3_hist_stage_revenue","candidate_logit_calibrated_revenue"]].isna().any().any():
        raise RuntimeError("Could not match previously saved frozen 20k predictions")
    bootstrap,_=_bootstrap_deals(results,
        revenue_cols=cols+["baseline_3_hist_stage_revenue","candidate_logit_calibrated_revenue"],
        prob_cols={"observable": "observable_large_sample_prob", "privileged": "hidden_enriched_proxy_prob"},
        actual_revenue_col=rev,ycol=y,seed=2029,n_boot=n_boot)
    ci=[]
    for name in cols:
        for base_col in ["baseline_3_hist_stage_revenue", "candidate_logit_calibrated_revenue"]:
            diff=bootstrap[name]-bootstrap[base_col]
            ci.append({"comparison":f"{name} minus {base_col}",
                       "bootstrap_delta_p2_5":float(diff.quantile(.025)),
                       "bootstrap_delta_p97_5":float(diff.quantile(.975))})
    out_dir=root/"results"/"benchmarks"
    out_dir.mkdir(parents=True,exist_ok=True)
    results.to_csv(out_dir/f"benchmark_test_predictions_{horizon}d.csv",index=False)
    aggregate.to_csv(out_dir/f"benchmark_revenue_metrics_{horizon}d.csv",index=False)
    pd.DataFrame(records).to_csv(out_dir/f"benchmark_probability_metrics_{horizon}d.csv",index=False)
    pd.DataFrame(ci).to_csv(out_dir/f"benchmark_bootstrap_deltas_{horizon}d.csv",index=False)
    (out_dir/"donor_manifest.json").write_text(json.dumps(donor_manifest,indent=2))
    summary={"target_seed":int(cfg["seed"]),"donor_seeds":n_donor_seeds,
             "donor_opportunities_per_seed":donor_opportunities,
             "total_donor_opportunities":n_donor_seeds*donor_opportunities,
             "donor_training_rows":len(train),"donor_calibration_rows":len(cal),
             "test_rows":len(results),"results":aggregate.to_dict(orient="records"),
             "probability_metrics":records,"bootstrapped_mae_differences":ci,
             "crucial_caveat":"The hidden-enriched model is a fitted privileged-information proxy, NOT an exact conditional-probability oracle. Neither fitted benchmark is a guaranteed statistical upper bound. All results on synthetic data."}
    (out_dir/"benchmark_summary.json").write_text(json.dumps(summary,indent=2))
    return summary


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--root",default=".")
    p.add_argument("--donor-seeds",type=int,default=20)
    p.add_argument("--donor-opportunities",type=int,default=2000)
    p.add_argument("--max-iter",type=int,default=200)
    p.add_argument("--bootstrap",type=int,default=250)
    a=p.parse_args()
    print(json.dumps(run(a.root,n_donor_seeds=a.donor_seeds,
                         donor_opportunities=a.donor_opportunities,
                         max_iter=a.max_iter,n_boot=a.bootstrap),indent=2))
