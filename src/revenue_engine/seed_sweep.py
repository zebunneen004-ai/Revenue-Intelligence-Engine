"""Independent synthetic-universe replication of the frozen 60-day experiment.

Uses the previously validated hyperparameters. Never chooses a winner using the
replication results. Small 2k seed sweep is preliminary; full-scale replication
must be reported separately.
"""
from __future__ import annotations
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.metrics import brier_score_loss

from .simulate import generate, clean_for_model
from .snapshots import build_snapshots, leakage_errors
from .mvp import _model, _platt_fit, _platt_apply, _aggregate_metrics

SIMPLE_CAT=["stage"]
SIMPLE_NUM=["stage_age_days"]
RICH_CAT=["stage","product","segment","region","rep_team"]
RICH_NUM=["stage_age_days","opportunity_age_days","log_amount","days_since_last_activity",
          "meetings_30d","emails_30d","calls_30d","stage_changes","stage_regressions",
          "close_date_revisions","amount_revisions"]


def _one(cfg:dict, seed:int, n_opportunities:int, simple_c:float, rich_c:float, H:int,
         stage_rates_fit_on_tv:bool=False) -> list[dict]:
    local=yaml.safe_load(yaml.safe_dump(cfg))
    local["seed"]=int(seed)
    local["simulation"]["n_opportunities"]=int(n_opportunities)
    local["simulation"]["regime_shift_enabled"]=False
    snaps=build_snapshots(clean_for_model(generate(local)),local,H)
    errors=leakage_errors(snaps,H)
    if errors:
        raise RuntimeError(f"Seed {seed} leakage: "+"; ".join(errors))
    train=snaps[snaps.era.eq("train")]
    val=snaps[snaps.era.eq("validation")]
    cal=snaps[snaps.era.eq("calibration")]
    test=snaps[snaps.era.eq("test")].copy()
    y=f"won_within_{H}"
    if min(len(train),len(val),len(cal),len(test))==0 or cal[y].nunique()<2:
        raise RuntimeError(f"Seed {seed}: insufficient rows/classes")
    tv=pd.concat([train,val],ignore_index=True)
    stage_fit=tv if stage_rates_fit_on_tv else train
    stage_rates=stage_fit.groupby("stage")[y].mean()
    global_rate=float(stage_fit[y].mean())
    test["stage_rate_revenue"]=test.amount*test.stage.map(stage_rates).fillna(global_rate)
    for name,cats,nums,C in [
        ("simple",SIMPLE_CAT,SIMPLE_NUM,simple_c),
        ("rich",RICH_CAT,RICH_NUM,rich_c)]:
        m=_model(cats,nums,C).fit(tv[cats+nums],tv[y])
        platt=_platt_fit(m.predict_proba(cal[cats+nums])[:,1],cal[y].to_numpy())
        p=_platt_apply(platt,m.predict_proba(test[cats+nums])[:,1])
        test[f"{name}_prob"]=p
        test[f"{name}_revenue"]=test.amount*p
    models=["stage_rate_revenue","simple_revenue","rich_revenue"]
    out=_aggregate_metrics(test,models,f"realized_revenue_{H}")
    brier={"simple_revenue":float(brier_score_loss(test[y],test.simple_prob)),
           "rich_revenue":float(brier_score_loss(test[y],test.rich_prob))}
    out["seed"]=seed
    out["n_opportunities"]=n_opportunities
    out["brier"]=out.model.map(brier)
    return out.to_dict(orient="records")


def run(root:str|Path=".", *,seed_count:int=20,first_seed:int=42001,n_opportunities:int=2000, horizon:int=60)->dict:
    root=Path(root).resolve()
    cfg=yaml.safe_load((root/"config"/"scale20k.yaml").read_text())
    summary=json.loads((root/"results"/"mvp_summary.json").read_text())
    sc=float(summary["baseline_5_C"])
    rc=float(summary["candidate_C"])
    records=[]
    for k in range(seed_count):
        seed=first_seed+k
        records.extend(_one(cfg,seed,n_opportunities,sc,rc,horizon))
    output=pd.DataFrame(records)
    pv=output.pivot(index="seed",columns="model",values="revenue_mae")
    pv["rich_minus_stage_rate"]=pv.rich_revenue-pv.stage_rate_revenue
    pv["rich_minus_simple"]=pv.rich_revenue-pv.simple_revenue
    pv["simple_minus_stage_rate"]=pv.simple_revenue-pv.stage_rate_revenue
    bp=output.pivot(index="seed",columns="model",values="brier")
    pv["rich_minus_simple_brier"]=bp.rich_revenue-bp.simple_revenue
    rv=output.pivot(index="seed",columns="model",values="relative_mae")
    for name in ["rich_revenue","simple_revenue","stage_rate_revenue"]:
        pv[f"{name}_relative_mae"]=rv[name]
    record=[]
    for col in ["rich_minus_stage_rate","rich_minus_simple","simple_minus_stage_rate","rich_minus_simple_brier"]:
        d=pv[col].dropna()
        record.append({"comparison":col,"median":float(d.median()),"q25":float(d.quantile(.25)),
                       "q75":float(d.quantile(.75)),"mean":float(d.mean()),
                       "n_seeds":len(d),"fraction_lt_0":float((d<0).mean())})
    out_dir=root/"results"/"seed_sweep"
    out_dir.mkdir(parents=True,exist_ok=True)
    output.to_csv(out_dir/"per_seed_model_metrics.csv",index=False)
    pv.to_csv(out_dir/"per_seed_deltas.csv")
    pd.DataFrame(record).to_csv(out_dir/"seed_distribution_summary.csv",index=False)
    result={"seed_count":seed_count,"first_seed":first_seed,
            "opportunities_per_seed":n_opportunities,
            "scope":"Independent synthetic-universe replications; frozen policy; previously selected C values; no test-based tuning.",
            "distribution":record,
            "limitation":"2k-per-seed sweep is NOT full 20k-scale multi-seed validation; all results on synthetic data."}
    (out_dir/"summary.json").write_text(json.dumps(result,indent=2))
    return result

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--root",default=".")
    p.add_argument("--seeds",type=int,default=20)
    p.add_argument("--first-seed",type=int,default=42001)
    p.add_argument("--opportunities",type=int,default=2000)
    args=p.parse_args()
    print(json.dumps(run(args.root,seed_count=args.seeds,
                         first_seed=args.first_seed,n_opportunities=args.opportunities),indent=2))
