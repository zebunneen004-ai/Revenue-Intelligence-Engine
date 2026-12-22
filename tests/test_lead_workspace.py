from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from revenue_engine.lead_workspace import LeadAnalyst, CommercialWorkspace
from revenue_engine.assistant.lead_router import propose_lead, PLAN_FIELDS
from revenue_engine.assistant.analyst_workspace import dispatch, render_page

def leads():
    return LeadAnalyst([
        {"lead_id":"a","created_date_gst":"2026-12-01","is_converted":True,"converted_opportunity_id":"o","country":"Saudi Arabia","lead_source":"Other","owner_id":"u"},
        {"lead_id":"b","created_date_gst":"2026-11-01","is_converted":False,"converted_opportunity_id":None,"country":"Saudi Arabia","lead_source":"Other","owner_id":"u"},
    ],datetime.fromisoformat("2026-12-06T12:00:00+04:00"),{"limitations":[]})

def workspace():
    from datetime import date
    opp=SimpleNamespace(day=date(2026,12,2),currency="USD",allowed={},
                        query=Mock(return_value={"status":"ok","metrics":{"count":1}}),
                        ask=Mock(return_value={"status":"ok"}))
    return CommercialWorkspace(opp,leads())

def test_structured_lead_query_and_dates():
    a=workspace()
    r=dispatch(a,{"query":{"metric":"lead_conversion","lead_country":"Saudi Arabia","lead_group_by":"country"}})
    assert r["metrics"]["lead_conversion_pct"]=="50.00"
    assert r["breakdown"]["Saudi Arabia"]["leads"]==2
    assert r["as_of"]=="2026-12-06" and r["currency"] is None
    assert dispatch(a,{"query":{"metric":"lead_count","lead_period":"last_month"}})["metrics"]["leads"]==1
    assert dispatch(a,{"query":{"metric":"lead_conversion","lead_period":"this_month"}})["metrics"]["lead_conversion_pct"]=="100.00"
    a.opportunities.query.assert_not_called()
    with pytest.raises(ValueError):
        dispatch(a,{"query":{"metric":"lead_conversion","forecast_category":"Commit"}})
    page=render_page(a,"token",local_enabled=True)
    assert '"lead_as_of": "2026-12-06"' in page
    assert "lead_conversion" in page

def test_exact_and_existing_opportunity_dispatch():
    a=workspace()
    assert dispatch(a,{"question":"What is our lead conversion percentage?"})["metrics"]["lead_conversion_pct"]=="50.00"
    assert dispatch(a,{"query":{"metric":"open_pipeline"}})["metrics"]["count"]==1
    a.opportunities.query.assert_called_once()

def test_ai_proposal_is_not_calculation():
    a=leads()
    t=Mock(return_value={"decision":"query",**dict.fromkeys(PLAN_FIELDS),"metric":"lead_conversion","lead_country":"Saudi Arabia"})
    r=propose_lead(a,"What proportion of leads in KSA have converted?","qwen3:4b",transport=t)
    assert r["status"]=="confirmation_required" and r["evidence"]==[] and "metrics" not in r
    assert a.query(r["query"])["metrics"]["lead_conversion_pct"]=="50.00"
    t.return_value["lead_country"]=None
    assert propose_lead(a,"What proportion of leads in KSA have converted?","qwen3:4b",transport=t)["status"]=="unavailable"
    t.reset_mock()
    assert propose_lead(a,"Delete all leads in KSA","qwen3:4b",transport=t)["status"]=="unavailable"
    t.assert_not_called()


@pytest.mark.parametrize("question",[
    "What proportion of leads in Saudi Arabia have converted?",
    "Show me lead conversion by country.",
    "What percentage of UAE leads are linked to opportunities?",
])
def test_no_invented_month(question):
    a=leads()
    # Add UAE to the test vocabulary to isolate the period check.
    a.allowed["lead_country"].append("United Arab Emirates")
    country=("Saudi Arabia" if "Saudi Arabia" in question else
             "United Arab Emirates" if "UAE" in question else None)
    t=Mock(return_value={"decision":"query",**dict.fromkeys(PLAN_FIELDS),
        "metric":"lead_conversion","lead_country":country,"lead_period":"this_month"})
    r=propose_lead(a,question,"qwen3:4b",transport=t)
    assert r["status"]=="unavailable" and r["routing_path"]=="lead_scope_mismatch"
    assert r["evidence"]==[] and "metrics" not in r
    t.return_value["lead_period"]=None
    r=propose_lead(a,question,"qwen3:4b",transport=t)
    assert r["status"]=="confirmation_required"
    assert "lead_period" not in r["query"]


def test_explicit_cohort_preserved_and_distinct_results():
    a=leads()
    t=Mock(return_value={"decision":"query",**dict.fromkeys(PLAN_FIELDS),
                         "metric":"lead_conversion","lead_period":"this_month"})
    r=propose_lead(a,"Conversion rate of leads created this month?","qwen3:4b",transport=t)
    assert r["status"]=="confirmation_required"
    assert a.query(r["query"])["metrics"]["lead_conversion_pct"]=="100.00"
    assert a.query({"metric":"lead_conversion"})["metrics"]["lead_conversion_pct"]=="50.00"
    t.return_value["lead_period"]=None
    assert propose_lead(a,"Conversion rate of leads created this month?","qwen3:4b",transport=t)["status"]=="unavailable"
    t.return_value["lead_period"]="last_month"
    r=propose_lead(a,"Conversion rate of leads created last month?","qwen3:4b",transport=t)
    assert r["status"]=="confirmation_required"
    assert a.query(r["query"])["metrics"]["lead_conversion_pct"]=="0.00"


@pytest.mark.parametrize("question",[
    "What is the lead conversion rate this month?",
    "How many leads converted last month?",
    "Lead conversion rate for November?",
    "How many leads were created in the last 90 days?",
    "Lead conversion for leads created this month and last month?",
])
def test_ambiguous_or_unsupported_dates_decline_before_model(question):
    t=Mock()
    r=propose_lead(leads(),question,"qwen3:4b",transport=t)
    assert r["status"]=="unavailable"
    t.assert_not_called()
