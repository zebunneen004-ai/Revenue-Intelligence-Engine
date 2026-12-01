from datetime import date
import pytest
from revenue_engine.v2_pipeline import make_snapshot
from revenue_engine.salesforce_commercial import enrich
from revenue_engine.salesforce_snapshot import save_snapshot
from revenue_engine.commercial_brief import load_commercial, report


def fixture(tmp_path):
    rows = [dict(opportunity_id="o1", status="open", amount="100.01", currency="USD"),
            dict(opportunity_id="o2", status="won", amount="50", currency="USD")]
    snap = make_snapshot(rows, as_of=date(2026,12,2),
                         scope="synthetic-opportunities-all-statuses", currency="USD")
    accounts = [{"Id":"a", "Name":"SYN - Account", "BillingCountry":"Qatar"}]
    recs = [dict(Id=i, AccountId="a", OwnerId="u", StageName="Qualification",
                 CloseDate="2026-12-01", ForecastCategoryName="Pipeline", Type=None)
            for i in ("o1","o2")]
    detail, summary = enrich(recs, accounts, snap)
    return save_snapshot(rows, {"as_of":"2026-12-02", "scope":snap.scope, "currency":"USD",
                                "records":2, "open_pipeline_minor_units":10001},
                         root=tmp_path, commercial=(detail, summary))


def test_brief(tmp_path):
    folder = fixture(tmp_path)
    result = report(*load_commercial(folder))
    assert "USD 100.01 across 1 opportunities" in result
    assert "1 open deals have a close date before" in result
    assert "100.0%" in result
    assert "not a revenue prediction" in result


@pytest.mark.parametrize("name", ["opportunities.csv","commercial_details.csv","commercial_summary.json"])
def test_tamper_rejected(tmp_path, name):
    folder = fixture(tmp_path)
    p = folder / name
    p.write_bytes(p.read_bytes() + b" ")
    with pytest.raises(ValueError, match="hash mismatch"):
        load_commercial(folder)
