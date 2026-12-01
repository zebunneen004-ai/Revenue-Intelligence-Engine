from datetime import date
from revenue_engine.salesforce_enriched_seed import generate, PREFIX


def test_enriched_seed_reconciles_and_is_reproducible():
    day = date(2026, 12, 2)
    tree, m, expected = generate(day)
    assert (tree, m, expected) == generate(day)
    assert m["accounts"] == 24 and m["opportunities"] == 120
    assert m["status_counts"] == {"won":24, "lost":12, "open":84}
    children = [r for a in tree["records"] for r in a["Opportunities"]["records"]]
    assert len({r["Name"] for r in children}) == 120
    assert all(r["Name"].startswith(PREFIX) for r in children)
    assert all("OwnerId" not in r for r in children)
    assert len({r["attributes"]["referenceId"] for r in children}) == 120
    opened = [r for r in expected if r["status"] == "open"]
    assert set(m["open_by_forecast_category"]) == {"Pipeline","Best Case","Commit"}
    assert sum(g["count"] for g in m["open_by_forecast_category"].values()) == 84
    assert sum(g["amount_minor_units"] for g in m["open_by_forecast_category"].values()) == m["open_pipeline_minor_units"]
    assert m["weighted_open_minor_units"] == sum(r["Amount"]*r["Probability"] for r in opened)
    assert 0 < m["open_missing_type"] < 84
    assert 0 < m["open_missing_next_step"] < 84
    assert 0 < m["open_past_due"] < 84
    assert m["weighted_open_minor_units"] < m["open_pipeline_minor_units"]
