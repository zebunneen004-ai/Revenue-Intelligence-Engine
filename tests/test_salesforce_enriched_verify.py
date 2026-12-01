from datetime import date
import pytest
from revenue_engine.salesforce_enriched_seed import generate
from revenue_engine.salesforce_enriched_verify import verify

DAY = date(2026,12,2)


def export():
    _, _, expected = generate(DAY)
    rows = []
    for i, r in enumerate(expected):
        rows.append({**r, "Id": f"opp{i}", "AccountId": f"account{i//5}",
                     "Account": {"Name": r["account_name"], "BillingCountry": r["market"]},
                     "Type": r.get("Type"), "NextStep": r.get("NextStep"),
                     "IsClosed": r["status"] != "open", "IsWon": r["status"] == "won"})
    return {"status":0, "result":{"done":True,"totalSize":len(rows),"records":rows}}


def test_verifies_full_batch():
    result = verify(export(), DAY)
    assert result["verified_opportunities"] == 120
    assert result["verified_linked_accounts"] == 24
    assert result["open_pipeline_minor_units"] == 700350000
    assert result["weighted_open_minor_units"] == 369067500


@pytest.mark.parametrize("field,value", [("ForecastCategoryName","wrong"),("NextStep","wrong"),
    ("Probability",12),("Amount",1),("IsClosed",None),("AccountId","wrong")])
def test_rejects_mismatch(field,value):
    data = export()
    data["result"]["records"][0][field] = value
    with pytest.raises(ValueError, match="discrepancies"):
        verify(data, DAY)


def test_rejects_partial_export():
    data = export()
    data["result"]["done"] = False
    with pytest.raises(ValueError, match="incomplete"):
        verify(data, DAY)
