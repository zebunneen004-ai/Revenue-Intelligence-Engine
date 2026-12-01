import pytest

from revenue_engine.salesforce_enrichment_preflight import FIELDS, TEST_NAME, preflight
from revenue_engine.salesforce_readonly import SalesforceError

ORIGIN = "https://example.develop.my.salesforce.com"


def fake(*, missing=None, writable=False, category="Commit"):
    def request(url, **kwargs):
        if url.endswith("/token"):
            return {"instance_url": ORIGIN, "access_token": "test"}
        if url.endswith("/describe"):
            return {"createable": False, "updateable": writable, "deletable": False,
                    "fields": [{"name": f} for f in FIELDS if f != missing]}
        return {"done": True, "totalSize": 1, "records": [{
            "Id": "test", "Name": TEST_NAME, "Type": "New Customer",
            "ForecastCategoryName": category, "Probability": 90,
            "NextStep": "Confirm contract approval", "OwnerId": "owner"}]}
    return request


def test_preflight():
    result = preflight(ORIGIN, "key", "secret", transport=fake())
    assert result["status"] == "PASS"
    assert result["forecast_category"] == "Commit"
    assert result["next_step_matches"] is True


@pytest.mark.parametrize("options", [
    {"missing": "NextStep"}, {"writable": True}, {"category": "Pipeline"}])
def test_rejects_unverified_access_or_values(options):
    with pytest.raises(SalesforceError):
        preflight(ORIGIN, "key", "secret", transport=fake(**options))
