from pathlib import Path
import pandas as pd
import yaml
from revenue_engine.simulate import generate, clean_for_model
from revenue_engine.snapshots import build_snapshots, leakage_errors

ROOT=Path(__file__).resolve().parents[1]

def test_snapshot_no_basic_leakage():
    cfg=yaml.safe_load((ROOT/'config/mvp.yaml').read_text())
    cfg['simulation']['n_accounts']=60; cfg['simulation']['n_reps']=6; cfg['simulation']['n_opportunities']=180
    r=generate(cfg)
    snaps=build_snapshots(clean_for_model(r),cfg,60)
    assert leakage_errors(snaps,60)==[]
    assert (pd.to_datetime(snaps.created_at) <= pd.to_datetime(snaps.snapshot_date)).all()
    assert (pd.to_datetime(snaps.stage_entered_at) <= pd.to_datetime(snaps.snapshot_date)).all()


def test_open_week_expansion_matches_naive_calendar_join():
    # The optimized calendar expansion must reproduce the old Cartesian approach.
    from revenue_engine.snapshots import _snapshot_dates
    import numpy as np
    dates = pd.DataFrame({"snapshot_date": _snapshot_dates("2024-01-01", "2024-05-31")})
    opp = pd.DataFrame({
        "opportunity_id": ["A", "B", "C", "D"],
        "created_at": pd.to_datetime(["2023-12-30", "2024-01-12", "2024-05-30", "2024-06-01"]),
        "closed_at": pd.to_datetime(["2024-02-02", None, "2024-05-31", None]),
    })
    old = opp.merge(dates, how="cross")
    old = old[(old.created_at <= old.snapshot_date) & (old.closed_at.isna() | (old.closed_at > old.snapshot_date))]
    calendar = dates.snapshot_date.to_numpy(dtype="datetime64[ns]")
    first = np.searchsorted(calendar, opp.created_at.to_numpy(dtype="datetime64[ns]"), side="left")
    closed = opp.closed_at.to_numpy(dtype="datetime64[ns]")
    last = np.where(pd.isna(closed), len(calendar), np.searchsorted(calendar, closed, side="left"))
    counts = np.maximum(last-first, 0)
    opportunity_ix = np.repeat(np.arange(len(opp)), counts)
    offset = np.repeat(np.cumsum(counts)-counts, counts)
    date_ix = np.repeat(first, counts)+np.arange(len(opportunity_ix))-offset
    new = pd.DataFrame({"opportunity_id": opp.iloc[opportunity_ix].opportunity_id.to_numpy(), "snapshot_date": dates.iloc[date_ix].snapshot_date.to_numpy()})
    assert old[["opportunity_id","snapshot_date"]].sort_values(["opportunity_id","snapshot_date"]).reset_index(drop=True).equals(new.sort_values(["opportunity_id","snapshot_date"]).reset_index(drop=True))


def test_all_asof_histories_are_not_from_future():
    cfg=yaml.safe_load((ROOT/'config/mvp.yaml').read_text())
    cfg['simulation']['n_accounts']=80; cfg['simulation']['n_reps']=8; cfg['simulation']['n_opportunities']=220
    snap=build_snapshots(clean_for_model(generate(cfg)),cfg,60)
    for col in ['stage_entered_at','amount_observed_at','close_date_observed_at','forecast_observed_at']:
        assert (pd.to_datetime(snap[col]) <= pd.to_datetime(snap['snapshot_date'])).all()
    assert leakage_errors(snap,60) == []


def test_stage_age_and_changes_count_only_real_transitions():
    cfg=yaml.safe_load((ROOT/'config/mvp.yaml').read_text())
    cfg['simulation']['n_accounts']=80; cfg['simulation']['n_reps']=8; cfg['simulation']['n_opportunities']=220
    result=generate(cfg)
    snaps=build_snapshots(clean_for_model(result),cfg,60)
    stage=result.stage_history
    any_repeated=False
    for row in snaps.head(3000).itertuples(index=False):
        hist=stage[(stage.opportunity_id==row.opportunity_id) & (stage.entered_at<=row.snapshot_date) & (~stage.stage.isin(['Closed Won','Closed Lost']))].sort_values(['entered_at','event_index'])
        if hist.empty: continue
        meaningful = hist[hist.stage.ne(hist.stage.shift())]
        assert row.stage == meaningful.iloc[-1].stage
        assert row.stage_entered_at == meaningful.iloc[-1].entered_at
        assert row.stage_age_days == (row.snapshot_date-meaningful.iloc[-1].entered_at).days
        assert row.stage_changes == len(meaningful)-1
        if len(meaningful)<len(hist): any_repeated=True
    assert any_repeated, 'fixture must exercise repeated unchanged-stage events'


def test_future_asof_timestamp_is_detected():
    cfg=yaml.safe_load((ROOT/'config/mvp.yaml').read_text())
    cfg['simulation']['n_accounts']=45; cfg['simulation']['n_reps']=6; cfg['simulation']['n_opportunities']=120
    snap=build_snapshots(clean_for_model(generate(cfg)),cfg,60)
    corrupt=snap.copy()
    corrupt.loc[corrupt.index[0],'amount_observed_at']=pd.Timestamp(corrupt.iloc[0].snapshot_date)+pd.Timedelta(days=1)
    assert 'future amount_observed_at in snapshot' in leakage_errors(corrupt,60)
