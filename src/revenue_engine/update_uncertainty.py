"""Paired uncertainty of expanding-window revenue forecasts on synthetic data."""
from pathlib import Path
import json
import numpy as np
import pandas as pd

from .mvp import _bootstrap_deals, _aggregate_metrics

COLS = ["baseline_3_hist_stage_revenue", "baseline_5_stage_age_logit_revenue",
        "candidate_logit_calibrated_revenue"]


def moving_block_bootstrap(df: pd.DataFrame, cols: list[str], actual_col: str,
                           *, block_size: int=9, n_boot: int=1000, seed: int=2027) -> pd.DataFrame:
    """Re-draw consecutive weekly forecast dates, paired across all models.

    Captures calendar correlation from overlapping 60-day targets; it does not
    simultaneously model unique-deal resampling.
    """
    grouped=df.groupby("snapshot_date")[[actual_col]+cols].sum().sort_index()
    dates=grouped.index.to_numpy()
    if len(dates) < block_size:
        raise ValueError("Block size cannot exceed the number of snapshot dates")
    if not np.all(np.diff(dates).astype('timedelta64[D]') == np.timedelta64(7,'D')):
        raise ValueError("Moving-block bootstrap requires consecutive weekly dates")
    err=grouped[cols].to_numpy(float) - grouped[actual_col].to_numpy(float)[:,None]
    n=len(grouped)
    rng=np.random.default_rng(seed)
    out=[]
    for k in range(n_boot):
        anchors=rng.integers(0,n,size=int(np.ceil(n/block_size)))
        idx=np.concatenate([(np.arange(block_size)+a)%n for a in anchors])[:n]
        ma=np.abs(err[idx]).mean(axis=0)
        record={"replicate":k}
        record.update(dict(zip(cols,ma)))
        out.append(record)
    return pd.DataFrame(out)


def run(root: str|Path=".",*, horizon:int=60, n_deal_boot:int=300, n_block_boot:int=1000,
        block_size:int=9)->dict:
    root=Path(root)
    results=root/"results"
    df=pd.read_csv(results/f"expanding_test_predictions_{horizon}d.csv",parse_dates=["snapshot_date"])
    actual=f"realized_revenue_{horizon}"
    pmap={"simple":"baseline_5_stage_age_logit_prob","rich":"candidate_logit_calibrated_prob"}
    deals,probs=_bootstrap_deals(df,COLS,pmap,actual,f"won_within_{horizon}",
                                 seed=2027,n_boot=n_deal_boot)
    blocks=moving_block_bootstrap(df,COLS,actual,block_size=block_size,
                                  n_boot=n_block_boot,seed=2027)
    point=_aggregate_metrics(df,COLS,actual)
    comparisons=[]
    for name in COLS[1:]:
        base=COLS[0]
        for label,boot in [("deal_cluster",deals),("time_block",blocks)]:
            delta=boot[name]-boot[base]
            comparisons.append({"comparison":f"{name} minus {base}","method":label,
                                "point_delta_mae":float(point.set_index("model").loc[name,"revenue_mae"]-
                                                         point.set_index("model").loc[base,"revenue_mae"]),
                                "ci_lower":float(delta.quantile(.025)),
                                "ci_upper":float(delta.quantile(.975)),
                                "n_replicates":len(boot)})
    for label,boot in [("deal_cluster",deals),("time_block",blocks)]:
        delta=boot[COLS[2]]-boot[COLS[1]]
        comparisons.append({"comparison":f"{COLS[2]} minus {COLS[1]}","method":label,
                            "point_delta_mae":float(point.set_index("model").loc[COLS[2],"revenue_mae"]-
                                                     point.set_index("model").loc[COLS[1],"revenue_mae"]),
                            "ci_lower":float(delta.quantile(.025)),"ci_upper":float(delta.quantile(.975)),
                            "n_replicates":len(boot)})
    out=results/"update_uncertainty"
    out.mkdir(exist_ok=True)
    pd.DataFrame(comparisons).to_csv(out/"expanding_paired_ci.csv",index=False)
    summary={"time_block_size_weekly_snapshots":block_size,
             "deal_bootstrap_replicates":n_deal_boot,"block_bootstrap_replicates":n_block_boot,
             "comparison":comparisons,
             "warning":"Distinct one-way dependence checks, not a joint deal-and-time bootstrap. Results on synthetic data."}
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    return summary

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--root",default=".");a=p.parse_args()
    print(json.dumps(run(a.root),indent=2))
