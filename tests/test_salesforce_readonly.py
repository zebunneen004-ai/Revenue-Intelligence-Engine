import pytest
from revenue_engine.salesforce_readonly import check_connection, validate_origin, SalesforceError

DOMAIN = "https://synthetic-dev-ed.develop.my.salesforce.com"


@pytest.mark.parametrize("url", ["http://synthetic-dev-ed.develop.my.salesforce.com",
    "https://example.com", "https://synthetic-dev-ed.develop.my.salesforce.com.evil.com",
    "https://synthetic-dev-ed.develop.my.salesforce.com/path",
    "https://user@synthetic-dev-ed.develop.my.salesforce.com",
    "https://synthetic-dev-ed.develop.my.salesforce.com:443"])
def test_untrusted_domain_rejected(url):
    with pytest.raises(ValueError):
        validate_origin(url)


def fake_transport(*, write=False, empty=False, wrong_host=False):
    calls = []
    def fake(url, **kwargs):
        calls.append((url, kwargs))
        if url.endswith("/token"):
            assert kwargs["form"]["grant_type"] == "client_credentials"
            return {"access_token": "fake", "instance_url": "https://example.com" if wrong_host else DOMAIN}
        assert kwargs == {"token": "fake"}
        if url.endswith("/describe"):
            return {"createable": write, "updateable": False, "deletable": False}
        return {"records": [] if empty else [{"Amount": 100000, "StageName": "Qualification", "CloseDate": "2027-01-29"}]}
    return fake, calls


def test_read_only_connection():
    f, calls = fake_transport()
    r = check_connection(DOMAIN, "fake-key", "fake-secret", transport=f)
    assert r["status"] == "PASS"
    assert r["Opportunity"]["sample_amount"] == 100000
    assert len(calls) == 5
    assert all("form" not in kwargs for _, kwargs in calls[1:])


def test_write_permissions_fail_closed():
    f, calls = fake_transport(write=True)
    with pytest.raises(SalesforceError, match="write permissions"):
        check_connection(DOMAIN, "key", "secret", transport=f)
    assert len(calls) == 2


def test_cross_host_token_blocked():
    f, calls = fake_transport(wrong_host=True)
    with pytest.raises(SalesforceError, match="instance URL"):
        check_connection(DOMAIN, "key", "secret", transport=f)
    assert len(calls) == 1


def test_empty_not_pass():
    f, _ = fake_transport(empty=True)
    assert check_connection(DOMAIN, "key", "secret", transport=f)["status"] == "NO_VISIBLE_SYNTHETIC_RECORDS"
