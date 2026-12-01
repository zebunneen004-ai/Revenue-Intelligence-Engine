"""Sensitivity: give frozen horizon-stage rates the same fit-era rows as the logistic models.

The original run froze its stage-rate comparator on training rows only, while
both logits were finally fit on training+validation. This analysis quantifies
that small training-data inequality without overwriting prior results.
"""
from __future__ import annotations
from pathlib import Path
import json
import pandas as pd
from .mvp import _aggregate_metrics, _bootstrap_deals
from .update_uncertainty import moving_block_bootstrap


def run(root: str | Path=".",H:int=60,n_boot:int=300)->dict:
    root=Path(root).resolve();res=root/"results"
    snaps=pd.read_csv(res/f"mvp_snapshots_{H}d.csv", parse_dates=["snapshot_date"])
    fit=snaps[snaps.era.isin(["train","validation"])]
    pmap=fit.groupby("stage")[f"won_within_{H}"].mean().to_dict()
    fallback=float(fit[f"won_within_{H}"].mean())
    test=snaps[snaps.era.eq("test")][["opportunity_id","snapshot_date","amount",f"won_within_{H}",f"realized_revenue_{H}","stage"]].copy()
    test["stage_rate_train_val_revenue"]=test.amount*test.stage.map(pmap).fillna(fallback)
    orig=pd.read_csv(res/f"mvp_test_predictions_{H}d.csv",usecols=["opportunity_id","snapshot_date","baseline_3_hist_stage_revenue","baseline_5_stage_age_logit_revenue","candidate_logit_calibrated_revenue"])
    orig["snapshot_date"]=pd.to_datetime(orig.snapshot_date)
    test=test.merge(orig,on=["opportunity_id","snapshot_date"],validate="one_to_one",how="left")
    if test.isna().any().any():
        raise RuntimeError("Unmatched frozen test predictions in sensitivity")
    cols=["stage_rate_train_val_revenue","baseline_3_hist_stage_revenue", "baseline_5_stage_age_logit_revenue", "candidate_logit_calibrated_revenue"]
    point=_aggregate_metrics(test,cols,f"realized_revenue_{H}")
    deals,_=_bootstrap_deals(test,cols,{},f"realized_revenue_{H}",f"won_within_{H}",seed=2027,n_boot=n_boot)
    blocks=moving_block_bootstrap(test,cols,f"realized_revenue_{H}",block_size=9,n_boot=1000)
    ci=[]
    for label,b in [("deal_cluster",deals),("time_block",blocks)]:
        for name in cols[1:]:
            delta=b[name]-b[cols[0]]
            ci.append({"comparison":f"{name} minus {cols[0]}","method":label,
                       "ci_lower":float(delta.quantile(.025)),"ci_upper":float(delta.quantile(.975))})
    out=res/"frozen_stage_sensitivity";out.mkdir(exist_ok=True)
    point.to_csv(out/"revenue_metrics.csv",index=False)
    pd.DataFrame(ci).to_csv(out/"paired_ci.csv",index=False)
    summary={"historical_comparator":"training only","fairer_sensitivity":"training + validation",
             "original_frozen_stage_mae":float(point.set_index("model").loc["baseline_3_hist_stage_revenue","revenue_mae"]),
             "train_val_frozen_stage_mae":float(point.set_index("model").loc["stage_rate_train_val_revenue","revenue_mae"]),
             "stage_win_rates_train_val":pmap,
             "note":"No future test labels are used. Prior results preserved; this resolves a data-volume difference in the frozen baseline comparison. On synthetic data."}
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    return summary

if __name__=="__main__":
    import argparse
    a=argparse.ArgumentParser();a.add_argument("--root",default=".");x=a.parse_args()
    print(json.dumps(run(x.root),indent=2))
