"""Independently reconcile the shipped synthetic fact, dimensions and archived metrics."""
from pathlib import Path
import json, math
import pandas as pd
import numpy as np
import yaml

ROOT=Path(__file__).resolve().parents[1]

def audit(root=ROOT):
    root=Path(root); p=root/'powerbi/data'; f=pd.read_csv(p/'FactOpportunitySnapshot.csv'); models=pd.read_csv(p/'DimModel.csv'); m=dict(zip(models.model_name,models.forecast_column)); actual='realized_revenue_60'
    assert len(f)==89939 and f.snapshot_date.nunique()==60 and f.opportunity_id.nunique()==6992
    assert not f[['opportunity_id','snapshot_date']].duplicated().any()
    assert not f.isna().any().any()
    assert (f[['amount',actual,*m.values()]]>=0).all().all()
    assert np.isfinite(f[['amount',actual,*m.values()]].to_numpy()).all()
    assert f.won_within_60.isin([0,1]).all() and (f.loc[f.won_within_60.eq(0),actual]==0).all()
    assert f.stage.isin(['Prospect','Develop','Propose','Contract']).all()
    assert (f.stage_age_days>=0).all() and (f.opportunity_age_days>=f.stage_age_days).all()
    for c in ['baseline_5_stage_age_logit_prob','candidate_logit_calibrated_prob']: assert f[c].between(0,1).all()
    for name,key in [('DimDate','date'),('DimRegion','region'),('DimRep','rep_id'),('DimProduct','product'),('DimSegment','segment')]:
        d=pd.read_csv(p/f'{name}.csv')[key]; assert d.is_unique and set(d)==set(f['snapshot_date' if key=='date' else key])
    for revenue,prob in [('baseline_5_stage_age_logit_revenue','baseline_5_stage_age_logit_prob'),('candidate_logit_calibrated_revenue','candidate_logit_calibrated_prob')]:
        np.testing.assert_allclose(f[revenue],f.amount*f[prob],rtol=1e-10,atol=1e-6)
    w=f.groupby('snapshot_date')[[actual,'amount',*m.values()]].sum(); ref=pd.read_csv(root/'results/mvp_revenue_metrics_60d.csv').set_index('model'); wa=pd.read_csv(p/'WeeklyModelAudit.csv'); assert len(wa)==len(w)*len(m)
    rows=[]
    for name,col in m.items():
        e=w[col]-w[actual]; a=wa[wa.model_name.eq(name)].set_index('snapshot_date').sort_index(); assert a.index.equals(w.index)
        for key,vec in [('actual_aed',w[actual]),('forecast_aed',w[col]),('open_pipeline_aed',w.amount),('bias_aed',e),('absolute_error_aed',e.abs())]: np.testing.assert_allclose(a[key],vec,rtol=1e-10,atol=1e-5)
        mae=float(e.abs().mean()); bias=float(e.mean()); rmse=float(np.sqrt((e**2).mean())); rel=mae/w[actual].mean()
        for k,v in [('revenue_mae',mae),('forecast_bias',bias),('revenue_rmse',rmse),('relative_mae',rel)]: assert math.isclose(v,ref.loc[col,k],abs_tol=1e-5,rel_tol=1e-10)
        rows.append(dict(model=name,mae_aed=mae,bias_aed=bias,rmse_aed=rmse,relative_mae=rel,latest_forecast_aed=float(w[col].iloc[-1])))
    cfg=yaml.safe_load((root/'config/scale20k.yaml').read_text()); ev=cfg['evaluation']; h=pd.Timedelta(days=ev['horizon_days']); eras=['train','validation','calibration','test']
    for a,b in zip(eras,eras[1:]): assert pd.Timestamp(ev[a+'_end'])+h < pd.Timestamp(ev[b+'_start'])
    assert pd.Timestamp(ev['test_end'])+h <= pd.Timestamp(cfg['simulation']['end_date'])
    assert w.index.min()==ev['test_start'] and w.index.max()==ev['test_end']
    last=f[f.snapshot_date.eq(w.index.max())]; aged=float(last.loc[last.stage_age_days.ge(90),'amount'].sum())
    for c in ['stage','region','product','segment','rep_id']: assert math.isclose(last.groupby(c).amount.sum().sum(),last.amount.sum(),abs_tol=1e-5)
    out=dict(status='PASS',scope='Shipped synthetic CSV and archived aggregate metrics; not a fresh simulator rerun or Power BI runtime test',rows=len(f),unique_opportunities=f.opportunity_id.nunique(),dates=len(w),duplicates=0,latest=dict(date=w.index.max(),pipeline_aed=float(last.amount.sum()),opportunities=int(last.opportunity_id.nunique()),actual_aed=float(last[actual].sum()),aged_aed=aged,aged_share=aged/last.amount.sum()),models=sorted(rows,key=lambda x:x['mae_aed']),chronology='60-day maturity gap checked between all four configured eras; test outcomes mature by simulation end')
    return out

if __name__=='__main__':
    out=audit(); print(json.dumps(out,indent=2)); (ROOT/'results/release_audit.json').write_text(json.dumps(out,indent=2)+'\n')
