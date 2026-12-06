from unittest.mock import Mock
from types import SimpleNamespace
import pytest
from revenue_engine.multi_query import propose, execute
from revenue_engine.analyst_workspace import dispatch

def fixture():
    a=Mock()
    a.base.side_effect=lambda q:{"query":q,"source":"synthetic","as_of":"2026-12-07","currency":"USD"}
    a.unavailable.side_effect=lambda message:{"status":"unavailable","answer":message,"evidence":[]}
    a.query.side_effect=lambda q:{**a.base(q),"status":"ok","metrics":{"count":1},"evidence":[]}
    return a

def test_multi_plan_review_and_execution():
    a=fixture()
    queries=[{"metric":"open_pipeline","market":"Saudi Arabia"},{"metric":"weighted_pipeline","market":"Saudi Arabia"}]
    transport=Mock(return_value={"decision":"query","queries":queries})
    r=propose(a,"Show open and weighted pipeline in Saudi Arabia",SimpleNamespace(local_only=True,model="qwen3:4b"),transport=transport)
    assert r["status"]=="confirmation_required"
    a.query.assert_not_called()
    result=dispatch(a,{"plan":r["query"]["plan"]})
    assert len(result["results"])==2 and a.query.call_count==2
    assert result["evidence"]==[]

def test_invalid_second_query_never_runs_first():
    a=fixture()
    with pytest.raises(ValueError):
        execute(a,[{"metric":"open_pipeline"},{"metric":"delete"}])
    a.query.assert_not_called()

def test_explicit_market_omission_declines():
    a=fixture()
    transport=Mock(return_value={"decision":"query","queries":[{"metric":"open_pipeline"},{"metric":"weighted_pipeline"}]})
    assert propose(a,"Open and weighted pipeline in UAE",SimpleNamespace(local_only=True,model="qwen3:4b"),transport=transport)["status"]=="unavailable"
    a.query.assert_not_called()

def test_unsupported_request_never_calls_model():
    a=fixture()
    transport=Mock()
    assert propose(a,"Show meetings and pipeline",SimpleNamespace(local_only=True,model="qwen3:4b"),transport=transport)["status"]=="unavailable"
    transport.assert_not_called()
