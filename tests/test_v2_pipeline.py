from datetime import date
import pytest
from revenue_engine.v2_pipeline import make_snapshot, reconcile, load_snapshot


def row(oid, amount="10.00", status="open", currency="AED"):
    return dict(opportunity_id=oid, status=status, amount=amount, currency=currency)


def snap(rows, day=1, scope="new-business", currency="AED"):
    return make_snapshot(rows, as_of=date(2026, 1, day), scope=scope, currency=currency)


def test_all_movements_reconcile_exactly():
    a = snap([row("won", "10"), row("lost", "20"), row("gone", "30"),
              row("up", "40"), row("down", "50"), row("reopen", "60", "lost"),
              row("same", "70")])
    b = snap([row("won", "12", "won"), row("lost", "20", "lost"),
              row("up", "45.01"), row("down", "48"), row("reopen", "60"),
              row("same", "70"), row("new", "5.02")], 8)
    r = reconcile(a, b)
    assert r["opening_pipeline_cents"] == 22000
    assert r["closing_pipeline_cents"] == 22803
    assert r["movement_cents"] == {
        "newly_observed_open": 502, "reopened": 6000, "closed_won": -1000,
        "closed_lost": -2000, "missing_from_current": -3000,
        "amount_increase": 501, "amount_decrease": -200,
    }
    assert r["net_change_cents"] == 803
    assert r["unresolved_missing_count"] == 1
    assert len(r["evidence"]) == 7


def test_disappearance_not_loss_and_zero_value_transition_retained():
    r = reconcile(snap([row("a", "0"), row("b", "12")]), snap([], 8))
    assert r["movement_cents"]["closed_lost"] == 0
    assert r["unresolved_missing_count"] == 2
    assert r["movement_cents"]["missing_from_current"] == -1200


def test_no_movements_and_empty_snapshots():
    assert reconcile(snap([]), snap([], 8))["net_change_cents"] == 0
    assert reconcile(snap([row("x")]), snap([row("x")], 8))["evidence"] == []


@pytest.mark.parametrize("amount", ["-1", "1.001", "NaN", "1,000", "", "1e2", " 2"])
def test_invalid_amounts_rejected(amount):
    with pytest.raises(ValueError):
        snap([row("a", amount)])


def test_duplicates_rejected():
    with pytest.raises(ValueError, match="Duplicate"):
        snap([row("a"), row("a")])


def test_currency_and_status_mismatch_rejected():
    with pytest.raises(ValueError, match="Currency"):
        snap([row("a", currency="USD")])
    with pytest.raises(ValueError, match="Unmapped"):
        snap([row("a", status="maybe")])


def test_scope_and_chronology_mismatch_rejected():
    with pytest.raises(ValueError, match="scope"):
        reconcile(snap([]), snap([], 8, scope="all-business"))
    with pytest.raises(ValueError, match="later"):
        reconcile(snap([], 8), snap([]))
    with pytest.raises(ValueError, match="currency"):
        reconcile(snap([]), snap([], 8, currency="USD"))


def test_csv_contract(tmp_path):
    path = tmp_path / "snapshot.csv"
    path.write_text("opportunity_id,status,amount,currency\nA,open,10.23,AED\n")
    s = load_snapshot(path, as_of=date(2026, 1, 1), scope="all", currency="AED")
    assert s.rows["A"].cents == 1023
    path.write_text("opportunity_id,status,amount,currency\nA,open,10.23,AED,extra\n")
    with pytest.raises(ValueError):
        load_snapshot(path, as_of=date(2026, 1, 1), scope="all", currency="AED")
