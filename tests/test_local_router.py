from datetime import date
from unittest.mock import Mock
import json
import pytest
from revenue_engine.grounded_query import Analyst
from revenue_engine.assistant.llm_router import FIELDS
from revenue_engine.assistant.local_router import LocalRouter, request_plan, ENDPOINT
from revenue_engine.assistant.analyst_workspace import dispatch, render_page

def fixture():
    return Analyst({"as_of":"2026-12-02","currency":"USD"},
        {"open_pipeline_minor_units":12345,"status_counts":{"open":1}},
        [dict(opportunity_id="private-id",account_id="x",owner_id="u",market="Qatar",
        status="open",amount_minor_units=12345,forecast_category="Commit",
        opportunity_type="New Customer",close_date=date(2026,12,3))],
        {"private-id":{"probability":"90","next_step_present":False}})

def plan(**kw):
    return {"decision":"query",**dict.fromkeys(FIELDS),**kw}

def test_local_routing_and_grounding():
    a=fixture()
    t=Mock(return_value=plan(metric="open_pipeline",market="Qatar"))
    r=LocalRouter(transport=t).ask(a,"How much open pipeline in Qatar?")
    t.assert_called_once_with("qwen3:4b","How much open pipeline in Qatar?")
    assert r["metrics"]["amount_minor_units"]==12345
    assert r["evidence"][0]["opportunity_id"]=="private-id"
    assert "Local AI" in r["interpreter"]
    assert '"local_enabled": true' in render_page(a,"token",local_enabled=True)

def test_no_cloud_or_unvalidated_fallback():
    with pytest.raises(ValueError):
        LocalRouter("qwen3:cloud")
    t=Mock(side_effect=OSError("network failure"))
    router=LocalRouter(transport=t)
    assert router.ask(fixture(),"What is our open pipeline?")["status"]=="ok"
    t.assert_not_called()
    assert router.ask(fixture(),"unknown question")["status"]=="unavailable"
    t.assert_called_once()
    bad=Mock(return_value=plan(metric="open_pipeline",amount=100))
    assert LocalRouter(transport=bad).ask(fixture(),"unknown question")["status"]=="unavailable"

@pytest.mark.parametrize("model", ["qwen3:4b", "qwen3:4b-instruct"])
def test_local_http_boundary(monkeypatch, model):
    from revenue_engine.assistant import local_router
    resp=Mock()
    resp.__enter__=Mock(return_value=resp)
    resp.__exit__=Mock(return_value=False)
    resp.read.return_value=json.dumps({"done":True,"done_reason":"stop","model":model,
        "message":{"role":"assistant","content":json.dumps(plan(metric="open_pipeline"))}}).encode()
    opener=Mock()
    opener.open.return_value=resp
    build=Mock(return_value=opener)
    monkeypatch.setattr(local_router,"build_opener",build)
    assert request_plan(model,"test question")["metric"]=="open_pipeline"
    req=opener.open.call_args.args[0]
    assert req.full_url==ENDPOINT
    payload = json.loads(req.data)
    assert payload["stream"] is False
    assert payload["model"] == model
    if model == "qwen3:4b-instruct":
        assert "think" not in payload
    else:
        assert payload["think"] is False
    assert json.loads(req.data)["messages"][-1]["content"]=="test question"
    assert build.call_args.args[0].proxies=={}
    assert "Authorization" not in req.headers
