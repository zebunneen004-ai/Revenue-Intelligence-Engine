from datetime import datetime, date
from revenue_engine.grounded_query import Analyst
import pytest
from revenue_engine.lead_workspace import LeadAnalyst, CommercialWorkspace
from revenue_engine.assistant.analyst_workspace import dispatch
from revenue_engine.assistant.country_ranking import execute

def workspace():
    rows=[]
    for country,flags in [("Saudi Arabia",[True,True,False]),("Qatar",[True,False,False]),("Oman",[True,True,False]),("Bahrain",[False])]:
        for i,flag in enumerate(flags):
            rows.append({"lead_id":f"{country}-{i}","created_date_gst":"2026-12-01",
                         "is_converted":flag,"converted_opportunity_id":None,
                         "country":country,"lead_source":"Other","owner_id":"demo"})
    lead=LeadAnalyst(rows,datetime.fromisoformat("2026-12-06T12:00:00+04:00"),{"limitations":[]})
    opp_rows=[dict(opportunity_id=oid,account_id=oid,owner_id="demo",market=country,status="open",
                   amount_minor_units=amount,forecast_category="Commit",opportunity_type="New Customer",close_date=close)
              for oid,country,amount,close in [("a","Qatar",10000,date(2026,12,10)),
                    ("b","Oman",20000,date(2026,12,2)),("c","Oman",30000,date(2027,1,5))]]
    opp=Analyst({"as_of":"2026-12-07","currency":"USD"},
        {"open_pipeline_minor_units":60000,"status_counts":{"open":3}},opp_rows,
        {r["opportunity_id"]:{"probability":"50","next_step_present":True} for r in opp_rows})
    return CommercialWorkspace(opp,lead)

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


def test_explicit_lead_creation_cohort_and_empty_denominator():
    a=workspace()
    p=dispatch(a,{"question":"Rank countries by lead conversion rate for leads created this month"})
    assert p["status"]=="confirmation_required" and p["query"]["ranking"]["period"]=="this_month"
    r=dispatch(a,{"ranking":p["query"]["ranking"]})
    assert len(r["evidence"])==10
    p=dispatch(a,{"question":"Rank countries by lead conversion rate for leads created last month"})
    r=dispatch(a,{"ranking":p["query"]["ranking"]})
    assert r["evidence"]==[] and all(g["rank"] is None for g in r["ranking"]["groups"])

def test_remaining_month_excludes_overdue_and_next_month():
    a=workspace()
    p=dispatch(a,{"question":"Rank GCC countries by open pipeline closing this month"})
    assert p["status"]=="confirmation_required"
    assert p["query"]["ranking"]["period"]=="current_month_remaining"
    r=dispatch(a,{"ranking":p["query"]["ranking"]})
    assert [g["value"] for g in r["ranking"]["groups"]]==["USD 100.00","USD 0.00"]
    assert len(r["evidence"])==1 and r["evidence"][0]["opportunity_id"]=="a"

def test_lowest_wording_and_wrong_domain():
    a=workspace()
    r=execute(a,{"metric":"lead_conversion","direction":"ascending"})
    assert "lowest lead conversion rate" in r["answer"]
    assert dispatch(a,{"question":"Rank countries by lead conversion rate closing this month"})["status"]=="unavailable"
    assert dispatch(a,{"question":"Rank countries by open pipeline for leads created this month"})["status"]=="unavailable"

def test_ambiguous_lead_date_decline_uses_lead_source():
    r=dispatch(workspace(),{"question":"Rank countries by lead conversion rate this month"})
    assert r["status"]=="unavailable" and r["as_of"]=="2026-12-06"
