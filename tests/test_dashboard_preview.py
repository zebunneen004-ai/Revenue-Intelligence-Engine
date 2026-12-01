"""Dashboard data audits based on an explicitly synthetic tiny fixture."""
from pathlib import Path

import pandas as pd
import pytest

from revenue_engine.dashboard_preview import MODELS, build_payload


def prepare(tmp_path: Path):
    base = tmp_path / "powerbi"
    (base / "data").mkdir(parents=True)
    (base / "olist").mkdir(parents=True)
    fact = pd.DataFrame([
        {"opportunity_id": "OP1", "snapshot_date": "2026-01-02", "stage": "Prospect", "rep_id": "REP1", "region": "UAE", "segment": "SMB", "product": "A", "amount": 100, "realized_revenue_60": 100, "won_within_60": 1, "stage_age_days": 95, "close_date_in_window_60": True, "baseline_5_stage_age_logit_prob": 0.7, "candidate_logit_calibrated_prob": 0.8},
        {"opportunity_id": "OP2", "snapshot_date": "2026-01-02", "stage": "Contract", "rep_id": "REP2", "region": "Oman", "segment": "Enterprise", "product": "B", "amount": 200, "realized_revenue_60": 0, "won_within_60": 0, "stage_age_days": 5, "close_date_in_window_60": False, "baseline_5_stage_age_logit_prob": 0.1, "candidate_logit_calibrated_prob": 0.2},
        {"opportunity_id": "OP1", "snapshot_date": "2026-01-09", "stage": "Proposal", "rep_id": "REP1", "region": "UAE", "segment": "SMB", "product": "A", "amount": 110, "realized_revenue_60": 110, "won_within_60": 1, "stage_age_days": 1, "close_date_in_window_60": True, "baseline_5_stage_age_logit_prob": 0.6, "candidate_logit_calibrated_prob": 0.7},
        {"opportunity_id": "OP2", "snapshot_date": "2026-01-09", "stage": "Contract", "rep_id": "REP2", "region": "Oman", "segment": "Enterprise", "product": "B", "amount": 200, "realized_revenue_60": 0, "won_within_60": 0, "stage_age_days": 12, "close_date_in_window_60": False, "baseline_5_stage_age_logit_prob": 0.1, "candidate_logit_calibrated_prob": 0.1},
    ])
    for i, (_, col) in enumerate(MODELS):
        fact[col] = [30+i,40+i,35+i,45+i]
    fact.to_csv(base / "data" / "FactOpportunitySnapshot.csv", index=False)
    audit = []
    for t, f in fact.groupby("snapshot_date"):
        for name, col in MODELS:
            audit.append({"snapshot_date": t, "model_name": name, "forecast_aed": f[col].sum(), "actual_aed": f.realized_revenue_60.sum()})
    pd.DataFrame(audit).to_csv(base / "data" / "WeeklyModelAudit.csv", index=False)
    pd.DataFrame([{"model": "baseline_origin_smoothed", "brier": 0.07}]).to_csv(base / "olist" / "OlistModelMetrics.csv", index=False)
    pd.DataFrame([{"origin": "email", "leads": 10, "observed_rate": 0.1, "baseline_probability": 0.12}]).to_csv(base / "olist" / "OlistLeadSourceSummary.csv", index=False)
    pd.DataFrame([{"cohort": "test", "leads": 10, "wins": 1, "recorded_60d_rate": 0.1}]).to_csv(base / "olist" / "OlistCohortRates.csv", index=False)
    return fact, base


def test_dashboard_payload_reconciles_by_date_and_dimension(tmp_path):
    fact, base = prepare(tmp_path)
    payload = build_payload(tmp_path)
    assert payload["checks"]["reconciled"]
    assert payload["checks"]["n_snapshot_rows"] == 4
    assert len(payload["dates"]) == 2
    assert len(payload["models"]) == 6
    all_rows = [r for r in payload["synthetic"] if r["d"] == "all"]
    assert [r["a"] for r in all_rows] == [100, 110]
    assert [r["n"] for r in all_rows] == [2, 2]
    assert payload["olist"]["models"][0]["model"] == "baseline_origin_smoothed"
    assert all_rows[0]["stale"] == 1


def test_dashboard_rejects_duplicate_deal_weeks(tmp_path):
    f, base = prepare(tmp_path)
    pd.concat([f, f.iloc[[0]]]).to_csv(base / "data" / "FactOpportunitySnapshot.csv", index=False)
    with pytest.raises(ValueError, match="Duplicated opportunity-week"):
        build_payload(tmp_path)


def test_dashboard_rejects_forecast_mismatch(tmp_path):
    f, base = prepare(tmp_path)
    a = pd.read_csv(base / "data" / "WeeklyModelAudit.csv")
    a.loc[0, "forecast_aed"] += 100
    a.to_csv(base / "data" / "WeeklyModelAudit.csv", index=False)
    with pytest.raises(AssertionError, match="Forecast aggregation"):
        build_payload(tmp_path)
