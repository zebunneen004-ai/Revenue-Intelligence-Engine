from datetime import date
import pytest
from revenue_engine.weekly_movement import demo_pair, captured, render
from revenue_engine.v2_pipeline import reconcile
from revenue_engine.salesforce_snapshot import save_snapshot


def test_all_seven_movement_types():
    a, b = demo_pair()
    r = reconcile(a, b)
    assert r["opening_pipeline_cents"] == 35000000
    assert r["closing_pipeline_cents"] == 36000000
    assert r["net_change_cents"] == 1000000
    assert r["movement_cents"] == {
        "newly_observed_open": 15000000, "reopened": 3000000,
        "closed_won": -10000000, "closed_lost": -6000000,
        "missing_from_current": -2000000, "amount_increase": 2000000,
        "amount_decrease": -1000000}
    assert r["unresolved_missing_count"] == 1
    assert "FICTIONAL DEMO" in render(r, demo=True)
    assert "not booked revenue" in render(r, demo=True)


def test_same_day_rejected():
    a, _ = demo_pair()
    with pytest.raises(ValueError, match="strictly later"):
        reconcile(a, a)


def test_capture_integrity(tmp_path):
    rows = [dict(opportunity_id="x", status="open", amount="100", currency="USD")]
    folder = save_snapshot(rows, dict(as_of="2026-12-02", scope="synthetic-opportunities-all-statuses",
                                     currency="USD", records=1, open_pipeline_minor_units=10000),
                           root=tmp_path)
    assert captured(folder).as_of == date(2026, 12, 2)
    p = folder / "opportunities.csv"
    p.write_bytes(p.read_bytes() + b" ")
    with pytest.raises(ValueError, match="hash mismatch"):
        captured(folder)
