from __future__ import annotations
from pathlib import Path
import json
import numpy as np
import pandas as pd
import yaml
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss

from .qa import load_clean
from .snapshots import build_snapshots, leakage_errors
from .utils import ensure_dir, write_json


def _model(cat_cols, num_cols, C=1.0):
    prep = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), cat_cols),
        ("num", StandardScaler(), num_cols),
    ])
    return Pipeline([("prep", prep), ("lr", LogisticRegression(C=C, max_iter=2000))])


def _platt_fit(raw_prob: np.ndarray, y: np.ndarray) -> LogisticRegression:
    eps = 1e-6
    z = np.log(np.clip(raw_prob, eps, 1-eps) / np.clip(1-raw_prob, eps, 1-eps)).reshape(-1,1)
    cal = LogisticRegression(C=1e6, max_iter=1000)
    cal.fit(z, y)
    return cal


def _platt_apply(cal, raw_prob: np.ndarray) -> np.ndarray:
    eps=1e-6
    z=np.log(np.clip(raw_prob,eps,1-eps)/np.clip(1-raw_prob,eps,1-eps)).reshape(-1,1)
    return cal.predict_proba(z)[:,1]


def _aggregate_metrics(df: pd.DataFrame, pred_cols: list[str], actual_col: str) -> pd.DataFrame:
    rows=[]
    actual = df.groupby("snapshot_date")[actual_col].sum()
    for c in pred_cols:
        pred = df.groupby("snapshot_date")[c].sum()
        aligned = pd.concat([actual.rename("actual"), pred.rename("pred")], axis=1).fillna(0)
        err=aligned.pred-aligned.actual
        mae=float(np.mean(np.abs(err)))
        rmse=float(np.sqrt(np.mean(err**2)))
        bias=float(np.mean(err))
        denom=float(np.mean(aligned.actual))
        rows.append({"model":c,"revenue_mae":mae,"relative_mae":mae/denom if denom else np.nan,"revenue_rmse":rmse,"forecast_bias":bias,"n_snapshot_dates":len(aligned)})
    return pd.DataFrame(rows)


def _bootstrap_deals(df: pd.DataFrame, revenue_cols: list[str], prob_cols: dict[str,str], actual_revenue_col: str, ycol: str, seed: int=2027, n_boot: int=500) -> tuple[pd.DataFrame,pd.DataFrame]:
    rng=np.random.default_rng(seed)
    deals=np.array(df.opportunity_id.unique())
    # Map row deal ids to integer positions for fast multiplicity lookup.
    deal_to_i={d:i for i,d in enumerate(deals)}
    row_deal=np.array([deal_to_i[x] for x in df.opportunity_id],dtype=int)
    snap_codes, snap_uniques=pd.factorize(df.snapshot_date,sort=True)
    actual=df[actual_revenue_col].to_numpy(float)
    pred_arr={c:df[c].to_numpy(float) for c in revenue_cols}
    y=df[ycol].to_numpy(float)
    probs={name:np.clip(df[col].to_numpy(float),1e-8,1-1e-8) for name,col in prob_cols.items()}

    rev_records=[]; prob_records=[]
    for b in range(n_boot):
        sample_idx=rng.integers(0,len(deals),size=len(deals))
        mult=np.bincount(sample_idx,minlength=len(deals)).astype(float)
        w=mult[row_deal]
        if w.sum()==0: continue
        actual_by=np.bincount(snap_codes,weights=w*actual,minlength=len(snap_uniques))
        row={"bootstrap":b}
        for c,a in pred_arr.items():
            pred_by=np.bincount(snap_codes,weights=w*a,minlength=len(snap_uniques))
            row[c]=float(np.mean(np.abs(pred_by-actual_by)))
        rev_records.append(row)

        prow={"bootstrap":b}
        for name,p in probs.items():
            denom=w.sum()
            prow[f"{name}_brier"]=float(np.sum(w*(p-y)**2)/denom)
            prow[f"{name}_logloss"]=float(-np.sum(w*(y*np.log(p)+(1-y)*np.log(1-p)))/denom)
        prob_records.append(prow)
    return pd.DataFrame(rev_records),pd.DataFrame(prob_records)


def _ci_table(boot: pd.DataFrame, point: pd.DataFrame, revenue_cols: list[str], candidate_col: str) -> pd.DataFrame:
    rows=[]
    pmap=point.set_index("model")["revenue_mae"].to_dict()
    for c in revenue_cols:
        vals=boot[c].to_numpy(float)
        rows.append({"model":c,"point_mae":float(pmap[c]),"bootstrap_p2_5":float(np.quantile(vals,.025)),"bootstrap_p97_5":float(np.quantile(vals,.975))})
    for c in revenue_cols:
        if c==candidate_col: continue
        delta=boot[candidate_col]-boot[c]
        rows.append({"model":f"DELTA candidate - {c}","point_mae":float(pmap[candidate_col]-pmap[c]),"bootstrap_p2_5":float(np.quantile(delta,.025)),"bootstrap_p97_5":float(np.quantile(delta,.975))})
    return pd.DataFrame(rows)


def run(config_path: str|Path="config/mvp.yaml") -> dict:
    config_path=Path(config_path)
    root=config_path.resolve().parents[1]
    cfg=yaml.safe_load(config_path.read_text())
    H=int(cfg["evaluation"]["horizon_days"])
    tables=load_clean(root)
    snaps=build_snapshots(tables,cfg,H)
    errors=leakage_errors(snaps,H)
    if errors:
        raise RuntimeError("Snapshot QA failed: "+"; ".join(errors))
    ensure_dir(root/"results")

    # Explicit maturity guard for every configured era.
    sim_end=pd.Timestamp(cfg["simulation"]["end_date"])
    if (pd.to_datetime(snaps.snapshot_date)+pd.Timedelta(days=H)>sim_end).any():
        raise RuntimeError("Immature horizon label detected: snapshot + H exceeds simulation end")

    snaps.to_csv(root/"results"/f"mvp_snapshots_{H}d.csv", index=False)
    ycol=f"won_within_{H}"
    train=snaps[snaps.era.eq("train")].copy(); val=snaps[snaps.era.eq("validation")].copy(); cal=snaps[snaps.era.eq("calibration")].copy(); test=snaps[snaps.era.eq("test")].copy()

    stage_w=cfg["evaluation"]["stage_weights"]
    fc_w=cfg["evaluation"]["forecast_category_weights"]
    inwin=f"close_date_in_window_{H}"
    global_rate=float(train[ycol].mean())
    stage_rates=train.groupby("stage")[ycol].mean().to_dict()

    b5_cat=["stage"]; b5_num=["stage_age_days"]; cand_C=[0.1,1.0,10.0]
    best_score=1e9; best_C=None
    for C in cand_C:
        m=_model(b5_cat,b5_num,C).fit(train[b5_cat+b5_num],train[ycol])
        score=brier_score_loss(val[ycol],m.predict_proba(val[b5_cat+b5_num])[:,1])
        if score<best_score: best_score,best_C=score,C
    tv=pd.concat([train,val],ignore_index=True)
    b5=_model(b5_cat,b5_num,best_C).fit(tv[b5_cat+b5_num],tv[ycol])
    b5_platt=_platt_fit(b5.predict_proba(cal[b5_cat+b5_num])[:,1],cal[ycol].to_numpy())

    cat=["stage","product","segment","region","rep_team"]
    num=["stage_age_days","opportunity_age_days","log_amount","days_since_last_activity","meetings_30d","emails_30d","calls_30d","stage_changes","stage_regressions","close_date_revisions","amount_revisions"]
    best_score_c=1e9; best_C_c=None
    for C in cand_C:
        m=_model(cat,num,C).fit(train[cat+num],train[ycol])
        score=brier_score_loss(val[ycol],m.predict_proba(val[cat+num])[:,1])
        if score<best_score_c: best_score_c,best_C_c=score,C
    candidate=_model(cat,num,best_C_c).fit(tv[cat+num],tv[ycol])
    platt=_platt_fit(candidate.predict_proba(cal[cat+num])[:,1],cal[ycol].to_numpy())

    def add_predictions(df):
        d=df.copy(); amount=d.amount.astype(float)
        d["baseline_1_raw_inwindow_revenue"]=np.where(d[inwin],amount,0.0)
        d["baseline_2_stage_weighted_revenue"]=np.where(d[inwin],amount*d.stage.map(stage_w).fillna(0.0),0.0)
        d["baseline_3_hist_stage_revenue"]=amount*d.stage.map(stage_rates).fillna(global_rate)
        d["baseline_4_forecast_category_revenue"]=np.where(d[inwin],amount*d.forecast_category.map(fc_w).fillna(0.0),0.0)
        p5_raw=b5.predict_proba(d[b5_cat+b5_num])[:,1]
        p5=_platt_apply(b5_platt,p5_raw)
        d["baseline_5_stage_age_logit_raw_prob"]=p5_raw
        d["baseline_5_stage_age_logit_prob"]=p5; d["baseline_5_stage_age_logit_revenue"]=amount*p5
        raw=candidate.predict_proba(d[cat+num])[:,1]; p=_platt_apply(platt,raw)
        d["candidate_logit_raw_prob"]=raw; d["candidate_logit_calibrated_prob"]=p; d["candidate_logit_calibrated_revenue"]=amount*p
        d[f"realized_revenue_const_amount_{H}"]=np.where(d[ycol].eq(1),amount,0.0)
        return d

    testp=add_predictions(test)
    revenue_cols=["baseline_1_raw_inwindow_revenue","baseline_2_stage_weighted_revenue","baseline_3_hist_stage_revenue","baseline_4_forecast_category_revenue","baseline_5_stage_age_logit_revenue","candidate_logit_calibrated_revenue"]
    actual_col=f"realized_revenue_{H}"
    rev=_aggregate_metrics(testp,revenue_cols,actual_col)
    rev_const=_aggregate_metrics(testp,revenue_cols,f"realized_revenue_const_amount_{H}")

    # Like-for-like operational subset where a rep-entered close date is inside the horizon.
    subset=testp[testp[inwin]].copy()
    rev_subset=_aggregate_metrics(subset,revenue_cols,actual_col) if len(subset) else pd.DataFrame()

    prob=pd.DataFrame([
        {"model":"baseline_5_stage_age_logit","brier":brier_score_loss(testp[ycol],testp["baseline_5_stage_age_logit_prob"]),"log_loss":log_loss(testp[ycol],testp["baseline_5_stage_age_logit_prob"],labels=[0,1])},
        {"model":"candidate_logit_calibrated","brier":brier_score_loss(testp[ycol],testp["candidate_logit_calibrated_prob"]),"log_loss":log_loss(testp[ycol],testp["candidate_logit_calibrated_prob"],labels=[0,1])},
    ])

    # Practical threshold is frozen from validation-era baseline scale before final-test interpretation.
    valp=add_predictions(val)
    val_metrics=_aggregate_metrics(valp,revenue_cols,actual_col)
    strongest_baseline=val_metrics[val_metrics.model.ne("candidate_logit_calibrated_revenue")].sort_values("revenue_mae").iloc[0]
    practical=float(cfg["evaluation"]["practical_mae_improvement"])
    threshold_record={
        "frozen_before_test_interpretation":True,
        "source_era":"validation",
        "validation_strongest_baseline":strongest_baseline["model"],
        "validation_strongest_baseline_mae":float(strongest_baseline["revenue_mae"]),
        "required_relative_mae_reduction":practical,
        "required_absolute_mae_reduction":float(strongest_baseline["revenue_mae"]*practical),
    }

    boot_rev,boot_prob=_bootstrap_deals(
        testp,revenue_cols,
        {"baseline5":"baseline_5_stage_age_logit_prob","candidate":"candidate_logit_calibrated_prob"},
        actual_col,ycol,seed=int(cfg["seed"])+101,n_boot=500
    )
    ci=_ci_table(boot_rev,rev,revenue_cols,"candidate_logit_calibrated_revenue")

    testp.to_csv(root/"results"/f"mvp_test_predictions_{H}d.csv",index=False)
    rev.to_csv(root/"results"/f"mvp_revenue_metrics_{H}d.csv",index=False)
    rev_const.to_csv(root/"results"/f"mvp_revenue_metrics_constant_amount_{H}d.csv",index=False)
    rev_subset.to_csv(root/"results"/f"mvp_revenue_metrics_inwindow_subset_{H}d.csv",index=False)
    prob.to_csv(root/"results"/f"mvp_probability_metrics_{H}d.csv",index=False)
    ci.to_csv(root/"results"/f"mvp_bootstrap_ci_{H}d.csv",index=False)
    boot_prob.to_csv(root/"results"/f"mvp_bootstrap_probability_{H}d.csv",index=False)
    write_json(threshold_record,root/"results"/"mvp_practical_threshold.json")

    # Determine honest headline from test results.
    best_test=rev.sort_values("revenue_mae").iloc[0]
    cand_mae=float(rev.loc[rev.model.eq("candidate_logit_calibrated_revenue"),"revenue_mae"].iloc[0])
    best_base=rev[rev.model.ne("candidate_logit_calibrated_revenue")].sort_values("revenue_mae").iloc[0]
    rel=(float(best_base.revenue_mae)-cand_mae)/float(best_base.revenue_mae)

    summary={
        "horizon_days":H,
        "snapshot_counts":snaps.groupby("era")["snapshot_date"].nunique().to_dict(),
        "row_counts":snaps.groupby("era").size().to_dict(),
        "positive_rates":snaps.groupby("era")[ycol].mean().to_dict(),
        "baseline_3_train_stage_rates":{k:float(v) for k,v in stage_rates.items()},
        "baseline_5_C":best_C,
        "candidate_C":best_C_c,
        "validation_brier_candidate_raw":best_score_c,
        "best_test_revenue_model":str(best_test.model),
        "best_test_revenue_mae":float(best_test.revenue_mae),
        "candidate_vs_best_baseline_relative_mae_change":float(rel),
        "test_revenue_metrics":rev.to_dict(orient="records"),
        "test_probability_metrics":prob.to_dict(orient="records"),
        "note":"All numerical results are on synthetic data."
    }
    write_json(summary,root/"results"/"mvp_summary.json")
    return summary

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(); p.add_argument("--config",default="config/mvp.yaml"); a=p.parse_args();
    print(json.dumps(run(a.config),indent=2,default=str))
