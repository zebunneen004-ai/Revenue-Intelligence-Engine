import pytest
from revenue_engine.salesforce_activity_preflight import inspect,OBJECTS
from revenue_engine.salesforce_readonly import SalesforceError

ORIGIN="https://example-dev-ed.develop.my.salesforce.com"

def fake(*,instance=ORIGIN,task_write=False,event_error=False,opp_queryable=True):
    calls=[]
    def transport(url,**kwargs):
        calls.append(url)
        assert url.startswith(ORIGIN+"/")
        if url.endswith("/token"):
            return {"access_token":"hidden-token","instance_url":instance}
        assert kwargs=={"token":"hidden-token"}
        assert url.endswith("/describe")
        obj=url.split("/")[-2]
        if obj=="Event" and event_error:
            raise SalesforceError("unavailable")
        fields=[{"name":n,"type":"string","filterable":True,"nillable":True} for n in OBJECTS[obj]]
        fields.extend([{"name":"Meeting_Outcome__c","type":"picklist","picklistValues":[{"value":"private"}]},
                       {"name":"Unrelated__c","type":"string"}])
        return {"createable":obj=="Task" and task_write,"updateable":False,"deletable":False,
                "queryable":opp_queryable if obj=="Opportunity" else True,"fields":fields}
    return transport,calls

def test_describe_only_and_allowlisted_output():
    transport,calls=fake()
    r=inspect(ORIGIN,"key","secret",transport=transport)
    assert len(calls)==4
    assert all(o["status"]=="METADATA_VISIBLE" for o in r["objects"].values())
    assert "CreatedDate" in r["objects"]["Opportunity"]["candidate_fields"]
    assert "Meeting_Outcome__c" in r["objects"]["Task"]["candidate_fields"]
    assert "Unrelated__c" not in str(r) and "private" not in str(r) and "hidden-token" not in str(r)
    assert not any("/query" in u for u in calls)

def test_individual_permission_and_access_failures():
    t,_=fake(task_write=True,event_error=True,opp_queryable=False)
    r=inspect(ORIGIN,"key","secret",transport=t)["objects"]
    assert r["Task"]["status"]=="BLOCKED_WRITE_PERMISSIONS"
    assert r["Event"]["status"]=="DESCRIBE_UNAVAILABLE"
    assert r["Opportunity"]["status"]=="BLOCKED_QUERYABILITY"
    assert all("candidate_fields" not in v for v in r.values())

def test_instance_mismatch_blocks_all_describes():
    t,calls=fake(instance="https://other.example")
    with pytest.raises(SalesforceError):
        inspect(ORIGIN,"key","secret",transport=t)
    assert len(calls)==1

def test_production_domain_rejected_before_auth():
    t,calls=fake()
    with pytest.raises(ValueError):
        inspect("https://example.my.salesforce.com","key","secret",transport=t)
    assert calls==[]
