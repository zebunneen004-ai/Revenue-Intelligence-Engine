from datetime import date
from revenue_engine.salesforce_seed import generate, MARKETS, PREFIX


def test_seed_is_deterministic_and_within_tree_limit():
    t, m = generate(date(2026, 12, 2))
    assert (t, m) == generate(date(2026, 12, 2))
    accounts = t["records"]
    opps = [o for a in accounts for o in a["Opportunities"]["records"]]
    assert len(accounts) == 24 and len(opps) == 120
    assert len(accounts) + len(opps) <= 200
    assert len({r["attributes"]["referenceId"] for r in accounts + opps}) == 144
    assert len({r["Name"] for r in accounts + opps}) == 144
    assert all(r["Name"].startswith(PREFIX) for r in accounts + opps)
    assert {a["BillingCountry"] for a in accounts} == set(MARKETS)
    assert m["status_counts"] == {"open": 84, "won": 24, "lost": 12}
    assert sum(o["Amount"] * 100 for o in opps if o["StageName"] not in {"Closed Won", "Closed Lost"}) == m["expected_open_amount_minor_units"]
    assert all(o["Amount"] > 0 for o in opps)


def test_seed_close_date_consistency():
    d = date(2026, 12, 2)
    t, _ = generate(d)
    for a in t["records"]:
        for o in a["Opportunities"]["records"]:
            close = date.fromisoformat(o["CloseDate"])
            if o["StageName"] in {"Closed Won", "Closed Lost"}:
                assert close <= d
            else:
                assert close > d
