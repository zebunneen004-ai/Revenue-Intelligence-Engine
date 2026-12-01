from pathlib import Path
import pandas as pd
import pytest
from revenue_engine.bi_exports import build_powerbi_inputs, MODEL_COLUMNS


def _tiny():
    rows=[]
    for date in ["2025-08-08", "2025-08-15"]:
        for i in range(4):
            x=dict(opportunity_id=f"OPP{i}", account_id=f"ACC{i}", snapshot_date=date,
                   rep_id="REP0",region="UAE",segment="SMB",product="Workflow",
                   stage="Proposal",forecast_category="Best Case",amount=100.,
                   stage_age_days=12, opportunity_age_days=45,
                   won_within_60=1 if i==0 else 0,
                   realized_revenue_60=100. if i==0 else 0.,
                   close_date_in_window_60=True,
                   baseline_5_stage_age_logit_prob=0.25,
                   candidate_logit_calibrated_prob=0.24)
            x.update({v: 100. if k=="Raw in-window pipeline" else 25. for k,v in MODEL_COLUMNS.items()})
            rows.append(x)
    return pd.DataFrame(rows)


def test_bi_export_no_duplicate_actuals(tmp_path):
    source=tmp_path/"source.csv"; dest=tmp_path/"bi"
    _tiny().to_csv(source,index=False)
    meta=build_powerbi_inputs(source,dest)
    assert meta["rows_fact"]==8
    fact=pd.read_csv(dest/"FactOpportunitySnapshot.csv")
    weekly=pd.read_csv(dest/"WeeklyModelAudit.csv")
    assert fact["realized_revenue_60"].sum()==200
    assert len(weekly)==12 # 6 models * 2 dates
    assert all(weekly.groupby("snapshot_date")["actual_aed"].nunique()==1)
    assert (weekly[weekly.model_name=="Historical stage rates"].actual_aed==100).all()


def test_bi_rejects_duplicate_grain(tmp_path):
    d=_tiny(); d=pd.concat([d,d.iloc[[0]]]); src=tmp_path/"in.csv"
    d.to_csv(src,index=False)
    with pytest.raises(ValueError,match="Duplicate"):
        build_powerbi_inputs(src,tmp_path/"out")
