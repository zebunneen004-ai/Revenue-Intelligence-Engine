from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from revenue_engine.lead_workspace import LeadAnalyst, CommercialWorkspace, propose_lead, PLAN_FIELDS
from revenue_engine.analyst_workspace import dispatch, render_page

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
