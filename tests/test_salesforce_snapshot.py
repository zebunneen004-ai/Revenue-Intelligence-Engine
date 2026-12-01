from decimal import Decimal
from pathlib import Path
import pytest
from revenue_engine.salesforce_readonly import SalesforceError
from revenue_engine.salesforce_snapshot import capture, query_all, save_snapshot, QUERY_FIELDS

DOMAIN = "https://synthetic-dev-ed.develop.my.salesforce.com"


def fake(*, amount=Decimal("100000.01"), currency=None, missing=False):
    def transport(url, **kwargs):
        if url.endswith("/token"):
            return {"access_token": "fake", "instance_url": DOMAIN}
        if url.endswith("/describe"):
            return {"createable": False, "updateable": False, "deletable": False,
                    "fields": [{"name": f} for f in QUERY_FIELDS + (("CurrencyIsoCode",) if currency else ())]}
        rec = dict.fromkeys(QUERY_FIELDS, None)
        rec.update(Id="006synthetic", Name="SYN - Example", Amount=amount,
                   IsClosed=False, IsWon=False)
        if currency:
            rec["CurrencyIsoCode"] = currency
        return {"totalSize": 0 if missing else 1, "done": True, "records": [] if missing else [rec]}
    return transport


def test_snapshot_and_hash(tmp_path):
    rows, m = capture(DOMAIN, "key", "secret", "USD", single_currency_confirmed=True, transport=fake())
    assert m["open_pipeline_minor_units"] == 10000001
    assert rows[0]["amount"] == "100000.01"
    out = save_snapshot(rows, m, root=tmp_path)
    assert (out / "opportunities.csv").is_file()
    assert "csv_sha256" in (out / "manifest.json").read_text()


@pytest.mark.parametrize("amount", [None, Decimal("0.001"), Decimal("-1")])
def test_invalid_amount(amount):
    with pytest.raises(SalesforceError):
        capture(DOMAIN, "k", "s", "USD", single_currency_confirmed=True, transport=fake(amount=amount))


def test_currency_must_be_verified_or_confirmed():
    with pytest.raises(SalesforceError, match="single currency"):
        capture(DOMAIN, "k", "s", "USD", transport=fake())
    with pytest.raises(SalesforceError, match="currency"):
        capture(DOMAIN, "k", "s", "USD", transport=fake(currency="AED"))


def test_no_visible_rows():
    with pytest.raises(SalesforceError, match="No visible"):
        capture(DOMAIN, "k", "s", "USD", single_currency_confirmed=True, transport=fake(missing=True))


def test_pagination():
    pages = iter([{"totalSize": 2, "done": False, "records": [{"Id": "a"}],
                   "nextRecordsUrl": "/services/data/v65.0/query/01g-example-1"},
                  {"totalSize": 2, "done": True, "records": [{"Id": "b"}]}])
    assert len(query_all(DOMAIN, "token", "SELECT Id FROM Opportunity", transport=lambda *a, **k: next(pages))) == 2


def test_cross_origin_locator_blocked():
    with pytest.raises(SalesforceError, match="locator"):
        query_all(DOMAIN, "token", "SELECT Id FROM Opportunity",
                  transport=lambda *a, **k: {"totalSize": 2, "done": False, "records": [],
                                             "nextRecordsUrl": "https://example.com/steal"})
