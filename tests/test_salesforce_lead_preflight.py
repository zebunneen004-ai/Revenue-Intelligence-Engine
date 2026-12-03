from urllib.parse import urlsplit,parse_qs
import pytest
from revenue_engine.salesforce_lead_preflight import check_leads,REQUIRED
from revenue_engine.salesforce_readonly import SalesforceError

ORIGIN="https://example-dev-ed.develop.my.salesforce.com"

def fake(*,write=False,missing=None,rows=(),instance=ORIGIN):
    calls=[]
    def transport(url,**kwargs):
        calls.append((url,kwargs))
        assert url.startswith(ORIGIN+"/")
        if url.endswith("/token"):
            return {"access_token":"dummy","instance_url":instance}
        assert kwargs=={"token":"dummy"}
        if url.endswith("/describe"):
            return {"createable":write,"updateable":False,"deletable":False,
                    "queryable":True,"fields":[{"name":f} for f in REQUIRED if f!=missing]}
        q=parse_qs(urlsplit(url).query)["q"][0]
        assert "Company LIKE 'SYN - LEAD - %'" in q
        return {"done":True,"totalSize":len(rows),"records":list(rows)}
    return transport,calls

def row(**kwargs):
    return {"Id":"a","Company":"SYN - LEAD - demo","CreatedDate":"2026-12-01T00:00:00Z",
            "IsConverted":True,"ConvertedOpportunityId":"opp","Country":"Qatar",
            "LeadSource":"Web","OwnerId":"owner",**kwargs}

def test_empty_is_read_pass_not_verified_conversion():
    t,calls=fake()
    r=check_leads(ORIGIN,"key","secret",transport=t)
    assert r["status"]=="READ_PREFLIGHT_PASS"
    assert r["visible_synthetic_leads"]==0 and r["conversion_rate_verified"] is False
    assert len(calls)==3

def test_read_counts_without_record_disclosure():
    t,_=fake(rows=[row(),row(Id="b",ConvertedOpportunityId=None),row(Id="c",IsConverted=False,ConvertedOpportunityId=None)])
    r=check_leads(ORIGIN,"key","secret",transport=t)
    assert r["visible_synthetic_leads"]==3
    assert r["visible_converted_leads"]==2
    assert r["visible_opportunity_linked_leads"]==1
    assert r["conversion_rate_verified"] is False
    assert "records" not in r

@pytest.mark.parametrize("options,status",[
    ({"write":True},"BLOCKED_WRITE_PERMISSIONS"),
    ({"missing":"IsConverted"},"BLOCKED_READ_OR_FIELDS")])
def test_blocked_before_query(options,status):
    t,calls=fake(**options)
    assert check_leads(ORIGIN,"key","secret",transport=t)["status"]==status
    assert len(calls)==2

@pytest.mark.parametrize("rows",[[row(),row()],[row(Company="Real")],[row(IsConverted=False)]])
def test_bad_records_rejected(rows):
    t,_=fake(rows=rows)
    with pytest.raises(SalesforceError):
        check_leads(ORIGIN,"key","secret",transport=t)

def test_unexpected_instance_rejected():
    t,calls=fake(instance="https://different.example")
    with pytest.raises(SalesforceError):
        check_leads(ORIGIN,"key","secret",transport=t)
    assert len(calls)==1
