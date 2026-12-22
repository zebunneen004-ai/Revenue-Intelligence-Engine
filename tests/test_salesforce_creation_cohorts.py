from datetime import datetime,timezone
from urllib.parse import parse_qs,urlsplit
import pytest
from revenue_engine.salesforce_creation_cohorts import capture,normalize,analyze,REQUIRED
from revenue_engine.salesforce_readonly import SalesforceError

ORIGIN="https://example-dev-ed.develop.my.salesforce.com"
FINISHED=datetime(2026,12,15,12,tzinfo=timezone.utc)

def row(i="a",created="2026-12-07T00:00:00Z",**kw):
    return {"Id":i,"Name":"SYN - example","CreatedDate":created,"OwnerId":"owner",
            "Amount":100,"IsClosed":False,"IsWon":False,"Type":"New Customer",**kw}

def test_cohorts_and_capture_status():
    rows=normalize([row(),row("b","2026-12-13T20:00:00Z"),
                    row("c","2026-12-06T19:59:59Z",IsClosed=True,IsWon=True),
                    row("d","2026-12-13T19:59:59Z",IsClosed=True)],FINISHED,"USD",False)
    r=analyze(rows,{"records":4,"reporting_date_gst":"2026-12-15","currency":"USD","source":"synthetic"})
    assert r["last_complete_week"]["metrics"]=={"created_count":2,"current_amount_minor_units":20000,
             "open_count":1,"won_count":0,"lost_count":1,"current_open_minor_units":10000}
    assert r["previous_week"]["metrics"]["won_count"]==1
    assert r["current_week_to_date"]["metrics"]["created_count"]==1
    assert r["complete_week_delta"]["created_count"]==1
    assert r["last_complete_week"]["by_owner"]["owner"]["created_count"]==2

@pytest.mark.parametrize("bad",[
    row(Name="Production"),row(Amount=None),row(Amount=0.001),
    row(created="2026-12-16T00:00:00Z"),row(IsWon=True),row(created="2026-12-07T00:00:00")
])
def test_bad_records(bad):
    with pytest.raises(ValueError):
        normalize([bad],FINISHED,"USD",False)

def test_duplicate():
    with pytest.raises(ValueError):
        normalize([row(),row()],FINISHED,"USD",False)

def fake(write=False):
    calls=[]
    def transport(url,**kw):
        calls.append(url)
        if url.endswith("/token"):
            return {"access_token":"dummy","instance_url":ORIGIN}
        assert kw=={"token":"dummy"}
        if url.endswith("/describe"):
            return {"createable":write,"updateable":False,"deletable":False,"queryable":True,"fields":[{"name":x} for x in REQUIRED]}
        q=parse_qs(urlsplit(url).query)["q"][0]
        assert "CreatedDate" in q and "WHERE Name LIKE 'SYN - %'" in q
        return {"done":True,"totalSize":1,"records":[row(created="2020-12-07T00:00:00Z")]}
    return transport,calls

def test_read_only_capture():
    t,c=fake()
    rows,m=capture(ORIGIN,"key","secret","USD",single_currency_confirmed=True,transport=t)
    assert len(c)==3 and len(rows)==1
    assert m["write_flags"]=={"createable":False,"updateable":False,"deletable":False}

def test_write_blocked():
    t,c=fake(True)
    with pytest.raises(SalesforceError):
        capture(ORIGIN,"key","secret","USD",single_currency_confirmed=True,transport=t)
    assert len(c)==2

def test_currency_confirmation():
    t,c=fake()
    with pytest.raises(SalesforceError):
        capture(ORIGIN,"key","secret","USD",transport=t)
    assert len(c)==2
