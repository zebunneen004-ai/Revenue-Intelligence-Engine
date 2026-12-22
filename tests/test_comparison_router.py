from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from revenue_engine.lead_workspace import LeadAnalyst, CommercialWorkspace
from revenue_engine.assistant.comparison_router import propose_comparison
from revenue_engine.assistant.analyst_workspace import dispatch

def workspace():
    rows=[{"lead_id":country,"created_date_gst":"2026-12-06","is_converted":flag,
           "converted_opportunity_id":None,"country":country,"lead_source":"Other","owner_id":"u"}
          for country,flag in [("Saudi Arabia",True),("United Arab Emirates",False),("Qatar",True)]]
    lead=LeadAnalyst(rows,datetime.fromisoformat("2026-12-06T12:00:00+04:00"),{"limitations":[]})
    return CommercialWorkspace(SimpleNamespace(day=lead.day,currency="USD",allowed={}),lead)

def router():
    return SimpleNamespace(local_only=True,model="qwen3:4b")

def test_comparison_proposal_then_explicit_calculation():
    a=workspace()
    t=Mock(return_value={"decision":"query","metric":"lead_conversion","countries":["Saudi Arabia","United Arab Emirates"]})
    r=propose_comparison(a,"Compare lead conversion between Saudi Arabia and UAE",router(),transport=t)
    assert r["status"]=="confirmation_required"
    assert r["evidence"]==[] and "metrics" not in r and "comparison" not in r
    answer=dispatch(a,{"comparison":r["query"]["comparison"]})
    assert answer["comparison"]["groups"][1]["difference_from_first"]=="-100.00 pp"

@pytest.mark.parametrize("countries",[["United Arab Emirates","Saudi Arabia"],["Saudi Arabia"],["Saudi Arabia","United Arab Emirates","Qatar"]])
def test_changed_countries_rejected(countries):
    t=Mock(return_value={"decision":"query","metric":"lead_conversion","countries":countries})
    assert propose_comparison(workspace(),"Compare lead conversion between Saudi Arabia and UAE",router(),transport=t)["status"]=="unavailable"

@pytest.mark.parametrize("question",[
    "Compare lead conversion between Saudi Arabia and UAE this month",
    "Compare lead conversion between Saudi Arabia and UAE for Partner Referral",
    "Compare lead conversion between Saudi Arabia and UAE excluding Qatar",
    "Compare lead conversion between Saudi Arabia and UAE by owner",
    "Compare lead conversion in Saudi Arabia",
    "Compare lead conversion and pipeline in Saudi Arabia vs UAE",
])
def test_unsupported_scope_declines_without_model(question):
    t=Mock()
    assert propose_comparison(workspace(),question,router(),transport=t)["status"]=="unavailable"
    t.assert_not_called()

def test_wrong_metric_rejected():
    t=Mock(return_value={"decision":"query","metric":"lead_count","countries":["Saudi Arabia","United Arab Emirates"]})
    assert propose_comparison(workspace(),"Compare lead conversion between Saudi Arabia and UAE",router(),transport=t)["status"]=="unavailable"

def test_offline_comparison_is_not_guessed():
    r=dispatch(workspace(),{"question":"Compare lead conversion in Saudi Arabia vs UAE"})
    assert r["status"]=="unavailable"


@pytest.mark.parametrize("question",[
    "Compare lead conversion between Saudi Arabia and UAE last month",
    "Compare lead conversion between Saudi Arabia and UAE between January and March",
    "Compare lead conversion between Saudi Arabia and UAE between 1 and 5",
    "Compare lead conversion between Saudi Arabia and UAE since yesterday",
])
def test_country_connector_does_not_bypass_date_guard(question):
    t=Mock()
    assert propose_comparison(workspace(),question,router(),transport=t)["status"]=="unavailable"
    t.assert_not_called()


def test_difference_between_countries_routes_to_review():
    t=Mock(return_value={"decision":"query","metric":"lead_conversion","countries":["Saudi Arabia","United Arab Emirates"]})
    r=propose_comparison(workspace(),"What is the difference between Saudi Arabia and UAE in lead conversion?",router(),transport=t)
    assert r["status"]=="confirmation_required"
    assert r["evidence"]==[]


def forecast_fixture():
    from revenue_engine.grounded_query import Analyst
    from datetime import date
    rows=[]
    for oid,category,amount,close in [
        ("a","Commit",16700000,date(2026,12,20)),
        ("b","Best Case",20000000,date(2026,12,22)),
        ("c","Commit",5000000,date(2026,12,1)),
        ("d","Best Case",3000000,date(2027,1,2))]:
        rows.append(dict(opportunity_id=oid,account_id=oid,owner_id="u",market="Qatar",status="open",
                         amount_minor_units=amount,forecast_category=category,opportunity_type="New Customer",close_date=close))
    return Analyst({"as_of":"2026-12-02","currency":"USD"},
        {"open_pipeline_minor_units":44700000,"status_counts":{"open":4}},rows,
        {r["opportunity_id"]:{"probability":"50","next_step_present":True} for r in rows})


def test_forecast_comparison_review_and_month_scope():
    a=forecast_fixture()
    model=Mock()
    proposal=propose_comparison(a,"Compare Commit and Best Case pipeline for this month.",router(),transport=model)
    model.assert_not_called()
    assert proposal["status"]=="confirmation_required"
    assert proposal["evidence"]==[] and "metrics" not in proposal
    q=proposal["query"]["comparison"]
    assert q["values"]==["Commit","Best Case"]
    assert q["filters"]=={"period":"current_month_remaining"}
    answer=dispatch(a,{"comparison":q})
    assert [g["raw_value"] for g in answer["comparison"]["groups"]]==[16700000,20000000]
    assert len(answer["evidence"])==2


@pytest.mark.parametrize("question",[
    "Compare Commit and Best Case pipeline for last month",
    "Compare Commit and Best Case pipeline for this month excluding Qatar",
    "Compare Commit and Best Case pipeline for this month including overdue",
])
def test_forecast_unsupported_scope_not_silently_dropped(question):
    a=forecast_fixture()
    model=Mock()
    assert propose_comparison(a,question,router(),transport=model)["status"]=="unavailable"
    model.assert_not_called()


def test_forecast_comparison_weighted_reverse_order():
    a=forecast_fixture()
    r=dispatch(a,{"question":"Compare Best Case versus Commit weighted pipeline for next 90 days"})
    assert r["status"]=="confirmation_required"
    q=r["query"]["comparison"]
    assert q["metric"]=="weighted_pipeline" and q["values"]==["Best Case","Commit"]
    assert q["filters"]=={"period":"next_90_days"}
