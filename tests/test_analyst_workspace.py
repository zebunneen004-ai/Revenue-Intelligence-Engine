import http.client
import json
import re
import threading

import pytest
from revenue_engine.assistant.analyst_workspace import dispatch, make_server, render_page
from revenue_engine.grounded_query import Analyst
from datetime import date


def fixture():
    rows=[dict(opportunity_id="a",account_id="x",owner_id="u",market="Qatar",status="open",
               amount_minor_units=10001,forecast_category="Commit",opportunity_type="New Customer",close_date=date(2026,12,3))]
    return Analyst({"as_of":"2026-12-02","currency":"USD"},
        {"open_pipeline_minor_units":10001,"status_counts":{"open":1}},rows,
        {"a":{"probability":"50","next_step_present":False}})


def test_dispatch():
    a=fixture()
    assert dispatch(a,{"question":"What is our open pipeline?"})["metrics"]["amount_minor_units"]==10001
    assert dispatch(a,{"question":"What is last week's revenue?"})["status"]=="unavailable"
    assert dispatch(a,{"query":{"metric":"review_queue","priority":"high"}})["metrics"]["count"]==1
    with pytest.raises(ValueError):
        dispatch(a,{"query":{"metric":"open_pipeline","sql":"SELECT *"}})
    with pytest.raises(ValueError):
        dispatch(a,{"question":" "})


def test_local_server_and_origin_token():
    with make_server(fixture(),0) as server:
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        port=server.server_port
        try:
            def request(method,path,body=None,headers=None):
                conn=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
                try:
                    conn.request(method,path,body=body,headers=headers or {})
                    r=conn.getresponse()
                    return r.status,r.read().decode()
                finally:
                    conn.close()
            status,page=request("GET","/")
            assert status==200
            config=json.loads(page.split('<script type="application/json" id="config">',1)[1].split("</script>",1)[0])
            h={"Content-Type":"application/json","Origin":f"http://127.0.0.1:{port}","X-Analyst-Token":config["token"]}
            body=json.dumps({"question":"What is our open pipeline?"})
            status,out=request("POST","/ask",body,h)
            assert status==200 and json.loads(out)["metrics"]["amount_minor_units"]==10001
            assert request("POST","/ask",body,{**h,"Origin":"https://example.com"})[0]==403
            assert request("POST","/ask",body,{**h,"X-Analyst-Token":"bad"})[0]==403
            assert request("GET","/",headers={"Host":"example.com"})[0]==403
            assert request("GET","/unknown")[0]==404
            assert request("POST","/ask",json.dumps({"query":{"metric":"write"}}),h)[0]==400
        finally:
            server.shutdown()
            worker.join(timeout=5)


@pytest.mark.parametrize("provider",["local","cloud"])
def test_ai_browser_requires_confirmation_before_calculation(provider):
    from unittest.mock import Mock
    from revenue_engine.assistant.local_router import LocalRouter
    from revenue_engine.assistant.llm_router import OpenAIRouter, FIELDS
    a=fixture()
    original=a.query
    a.query=Mock(wraps=original)
    t=Mock(return_value={"decision":"query",**dict.fromkeys(FIELDS),
                         "metric":"open_pipeline","market":"Qatar"})
    router=LocalRouter(transport=t) if provider=="local" else OpenAIRouter("fake-key",transport=t)
    proposal=dispatch(a,{"question":"Give me open deal value in Qatar."},router)
    assert proposal["status"]=="confirmation_required"
    assert proposal["query"]=={"metric":"open_pipeline","market":"Qatar"}
    assert "metrics" not in proposal and proposal["evidence"]==[]
    a.query.assert_not_called()
    result=dispatch(a,{"query":proposal["query"]},router)
    assert result["metrics"]["amount_minor_units"]==10001
    assert result["routing_path"]=="structured"
    a.query.assert_called_once_with(proposal["query"])
    assert t.call_count==1
    page=render_page(a,"token",local_enabled=True)
    assert "Confirm and calculate" in page and "Reject suggestion" in page


def test_invalid_proposal_fails_without_calculating():
    from unittest.mock import Mock
    from revenue_engine.assistant.local_router import LocalRouter
    from revenue_engine.assistant.llm_router import FIELDS
    a=fixture()
    a.query=Mock(wraps=a.query)
    t=Mock(return_value={"decision":"query",**dict.fromkeys(FIELDS),
                         "metric":"open_pipeline","market":"Oman"})
    result=dispatch(a,{"question":"Give me open pipeline in Oman."},LocalRouter(transport=t))
    assert result["status"]=="unavailable" and result["evidence"]==[]
    a.query.assert_not_called()


def test_predefined_question_still_calculates_directly():
    from unittest.mock import Mock
    from revenue_engine.assistant.local_router import LocalRouter
    t=Mock()
    result=dispatch(fixture(),{"question":"What is our open pipeline?"},LocalRouter(transport=t))
    assert result["status"]=="ok" and result["metrics"]["count"]==1
    t.assert_not_called()


def test_full_snapshot_overview_is_deterministic_and_separate():
    from revenue_engine.assistant.analyst_workspace import snapshot_overview
    from revenue_engine.lead_workspace import CommercialWorkspace, LeadAnalyst
    from datetime import datetime
    a=fixture()
    rows=[{"lead_id":"l","created_date_gst":"2026-12-06","is_converted":True,
           "converted_opportunity_id":None,"country":"Qatar","lead_source":"Other","owner_id":"u"}]
    leads=LeadAnalyst(rows,datetime.fromisoformat("2026-12-06T12:00:00+04:00"),{"limitations":[]})
    sections=snapshot_overview(CommercialWorkspace(a,leads))
    assert [s["date"] for s in sections]==["2026-12-02","2026-12-06"]
    assert [s["title"] for s in sections]==["Opportunity snapshot","Lead snapshot"]
    assert sections[0]["cards"][0]["value"]=="USD 100.01"
    assert sections[0]["cards"][1]["value"]=="USD 50.01"
    assert sections[1]["cards"][1]["value"]=="100.00%"
    assert sections[1]["cards"][2]["value"]=="0.00%"
    page=render_page(CommercialWorkspace(a,leads),"token")
    assert "Full snapshots" in page and "showComparisonChart" in page
    assert 'id="clear"' in page and page.count('id="clear"')==1


def test_structured_advanced_filters_through_dispatch():
    a=fixture()
    q={"metric":"open_pipeline","probability_operator":"gte","probability_threshold":"50","next_step":"missing"}
    result=dispatch(a,{"query":q})
    assert result["status"]=="ok" and result["metrics"]["amount_minor_units"]==10001
    assert result["evidence"][0]["probability"]=="50"
    assert result["evidence"][0]["next_step_present"] is False
    with pytest.raises(ValueError):
        dispatch(a,{"query":{"metric":"open_pipeline","probability_threshold":"50"}})
