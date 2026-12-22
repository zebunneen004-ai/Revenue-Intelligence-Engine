from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from revenue_engine.assistant.analyst_workspace import dispatch, render_page
from revenue_engine.lead_workspace import LeadAnalyst, CommercialWorkspace

def workspace():
    rows=[{"lead_id":c,"created_date_gst":"2026-12-06","is_converted":v,
           "converted_opportunity_id":None,"country":c,"lead_source":"Other","owner_id":"u"}
          for c,v in [("Saudi Arabia",True),("United Arab Emirates",False),("Qatar",True)]]
    lead=LeadAnalyst(rows,datetime.fromisoformat("2026-12-06T12:00:00+04:00"),{"limitations":[]})
    return CommercialWorkspace(SimpleNamespace(day=lead.day,currency="USD",allowed={},
        unavailable=lambda reason: {"status":"unavailable","answer":reason,"evidence":[],"limitations":[]}),lead)

FIRST={"metric":"lead_conversion","lead_country":"Saudi Arabia","lead_period":"this_month","lead_source":"Other"}
SECOND={**FIRST,"lead_country":"United Arab Emirates"}

def test_followup_preserves_filters_and_never_calculates_before_review():
    a=workspace()
    a.leads.query=Mock(wraps=a.leads.query)
    r=dispatch(a,{"question":"What about UAE?","context":[FIRST]})
    assert r["status"]=="confirmation_required" and r["query"]==SECOND
    assert r["evidence"]==[] and "metrics" not in r
    a.leads.query.assert_not_called()
    assert dispatch(a,{"query":r["query"]})["metrics"]["lead_conversion_pct"] in ("0.00", "0.0", 0)

@pytest.mark.parametrize("question", ["Compare the two.", "Can you compare the two?", "Could you please compare them?", "Please compare both"])
def test_comparison_preserves_order_and_common_filters(question):
    a=workspace()
    r=dispatch(a,{"question":question,"context":[FIRST,SECOND]})
    # Optional terminal period is handled as ordinary punctuation.
    assert r["status"]=="confirmation_required"
    c=r["query"]["comparison"]
    assert c["values"]==["Saudi Arabia","United Arab Emirates"]
    assert c["filters"]=={"lead_period":"this_month","lead_source":"Other"}
    assert dispatch(a,{"comparison":c})["comparison"]["groups"][1]["difference_from_first"]=="-100.00 pp"

@pytest.mark.parametrize("question,history",[
    ("What about UAE?",[]),("What about UAE last month?",[FIRST]),
    ("What about weighted pipeline?",[FIRST]),("Compare the two",[FIRST]),
    ("Compare them",[FIRST,{**SECOND,"lead_source":"invalid"}]),
    ("What about UAE?",[{**FIRST,"sql":"bad"}]),
    ("Compare them",[FIRST,{**SECOND,"lead_period":"last_month"}]),
    ("What about deleting UAE leads?",[FIRST]),
    ("Can you compare the two?",[FIRST]),
    ("Can you compare the two last month?",[FIRST,SECOND]),
])
def test_invalid_context_declines(question,history):
    a=workspace()
    a.leads.query=Mock()
    assert dispatch(a,{"question":question,"context":history})["status"]=="unavailable"
    a.leads.query.assert_not_called()

def test_metric_switch_within_domain():
    r=dispatch(workspace(),{"question":"What about lead count?","context":[FIRST]})
    assert r["query"]=={**FIRST,"metric":"lead_count"}

def test_page_context_and_clear():
    page=render_page(workspace(),"token",local_enabled=True)
    assert 'id="context"' in page and "updateContext(null)" in page


def test_review_gate_markup():
    page=render_page(workspace(),"token",local_enabled=True)
    assert 'id="reviewHint"' in page
    assert 'if(pendingReview)' in page
    assert 'pendingReview!==actions' in page
    assert 'finishReview();updateContext(null)' in page
