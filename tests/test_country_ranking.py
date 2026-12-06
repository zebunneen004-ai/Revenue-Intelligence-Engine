from datetime import datetime
from types import SimpleNamespace
import pytest
from revenue_engine.lead_workspace import LeadAnalyst, CommercialWorkspace
from revenue_engine.analyst_workspace import dispatch
from revenue_engine.country_ranking import execute

def workspace():
    rows=[]
    for country,flags in [("Saudi Arabia",[True,True,False]),("Qatar",[True,False,False]),("Oman",[True,True,False]),("Bahrain",[False])]:
        for i,flag in enumerate(flags):
            rows.append({"lead_id":f"{country}-{i}","created_date_gst":"2026-12-01",
                         "is_converted":flag,"converted_opportunity_id":None,
                         "country":country,"lead_source":"Other","owner_id":"demo"})
    lead=LeadAnalyst(rows,datetime.fromisoformat("2026-12-06T12:00:00+04:00"),{"limitations":[]})
    return CommercialWorkspace(SimpleNamespace(day=lead.day,currency="USD",allowed={}),lead)

def test_rank_with_ties_and_complete_evidence():
    a=workspace()
    p=dispatch(a,{"question":"Rank GCC countries by lead conversion rate"})
    assert p["status"]=="confirmation_required" and p["evidence"]==[]
    assert "ranking" not in p
    r=dispatch(a,{"ranking":p["query"]["ranking"]})
    groups=r["ranking"]["groups"]
    assert [g["group"] for g in groups]==["Oman","Saudi Arabia","Qatar","Bahrain"]
    assert [g["rank"] for g in groups]==[1,1,3,4]
    assert [g["value"] for g in groups]==["66.67%","66.67%","33.33%","0.00%"]
    assert len(r["evidence"])==10
    assert r["as_of"]=="2026-12-06"

def test_ascending():
    r=execute(workspace(),{"metric":"lead_conversion","direction":"ascending"})
    assert [g["group"] for g in r["ranking"]["groups"]]==["Bahrain","Qatar","Oman","Saudi Arabia"]

@pytest.mark.parametrize("q",["Rank GCC countries by lead conversion rate this month","Rank GCC countries by lead conversion rate excluding Oman","Rank GCC countries by lead conversion rate and open pipeline"])
def test_scope_not_silently_dropped(q):
    assert dispatch(workspace(),{"question":q})["status"]=="unavailable"

def test_invalid_structured_scope():
    with pytest.raises(ValueError):
        execute(workspace(),{"metric":"lead_conversion","direction":"descending","country":"Oman"})
