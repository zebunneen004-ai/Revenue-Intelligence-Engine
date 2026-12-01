from datetime import date
import pytest
from revenue_engine.v2_pipeline import make_snapshot
from revenue_engine.salesforce_commercial import enrich
from revenue_engine.salesforce_readonly import SalesforceError


def fixture():
    snapshot = make_snapshot([
        dict(opportunity_id="o1", status="open", amount="100.01", currency="USD"),
        dict(opportunity_id="o2", status="won", amount="25", currency="USD"),
    ], as_of=date(2026, 12, 2), scope="synthetic", currency="USD")
    accounts = [{"Id": "a", "Name": "SYN - Test", "BillingCountry": "Qatar"}]
    records = [dict(Id=i, AccountId="a", OwnerId="u", StageName="Qualification" if i=="o1" else "Closed Won",
                    CloseDate="2027-01-29", ForecastCategoryName=None, Type=None) for i in ("o1","o2")]
    return records, accounts, snapshot


def test_reconciled_groups():
    details, summary = enrich(*fixture())
    assert len(details) == 2
    assert summary["accounts"] == 1
    assert summary["status_counts"] == {"open": 1, "won": 1, "lost": 0}
    assert summary["open_pipeline_minor_units"] == 10001
    assert summary["open_pipeline_by_market"]["Qatar"]["open_pipeline_minor_units"] == 10001
    assert summary["open_pipeline_by_forecast_category"]["(Not set)"]["open_deals"] == 1


@pytest.mark.parametrize("mutation", ["missing_account", "duplicate", "unknown_country", "missing_deal", "real_account"])
def test_invalid_relationships(mutation):
    records, accounts, snap = fixture()
    if mutation == "missing_account":
        records[0]["AccountId"] = "unknown"
    elif mutation == "duplicate":
        records.append(records[0])
    elif mutation == "unknown_country":
        accounts[0]["BillingCountry"] = "Unknown"
    elif mutation == "missing_deal":
        records.pop()
    else:
        accounts[0]["Name"] = "Not synthetic"
    with pytest.raises(SalesforceError):
        enrich(records, accounts, snap)
