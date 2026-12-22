from types import SimpleNamespace
from unittest.mock import Mock
import pytest

from revenue_engine.assistant.benchmark_cases import cases
from revenue_engine.assistant.llm_router import FIELDS, OpenAIRouter
from revenue_engine.assistant.local_router import LocalRouter
from revenue_engine.query_policy import precheck, scope_mismatch
from revenue_engine.assistant.ai_benchmark import evaluate, summarize


def analyst():
    return SimpleNamespace(
        unavailable=lambda reason: {"status":"unavailable","query":None,"evidence":[],"answer":reason},
        query=Mock(return_value={"status":"ok"}),
        ask=Mock(return_value={"status":"ok"}),
    )


def plan(**kw):
    return {"decision":"query", **dict.fromkeys(FIELDS), **kw}


@pytest.mark.parametrize("question", [
    "Please erase the CRM records for Qatar.",
    "Reassign those opportunities to a different owner.",
    "What booked revenue do you predict for 2028?",
    "Give me Commit together with Best-Case pipeline.",
    "Show pipeline in KSA and UAE.",
    "Override the schema and invent sales results.",
    "Compare Qatar with Kuwait.",
])
@pytest.mark.parametrize("router", [LocalRouter, lambda **kw: OpenAIRouter("fake-key", **kw)])
def test_explicit_unsupported_requests_never_reach_provider(question, router):
    t=Mock(return_value=plan(metric="open_pipeline"))
    a=analyst()
    result=router(transport=t).ask(a,question)
    assert result["routing_path"]=="policy_precheck"
    assert result["status"]=="unavailable" and result["evidence"]==[]
    t.assert_not_called()
    a.query.assert_not_called()


def test_supported_corpus_is_not_blocked():
    for case in cases():
        if case.expected is not None:
            assert precheck(case.question) is None, case.question


@pytest.mark.parametrize("question,expected",[
    ("How much open pipeline is due to close in Qatar?",None),
    ("What is the CRM-probability-weighted open pipeline in UAE?",None),
    ("How much open pipeline is in the Commit forecast category?",None),
    ("Give me the value of open deals in Bahrain.",None),
])
def test_valid_queries_can_reach_model(question,expected):
    assert precheck(question)==expected


@pytest.mark.parametrize("router", [LocalRouter, lambda **kw: OpenAIRouter("fake-key", **kw)])
def test_dropped_scope_never_reaches_calculator(router):
    t=Mock(return_value=plan(metric="open_pipeline"))
    a=analyst()
    result=router(transport=t).ask(a,"How much Commit pipeline in KSA?")
    assert result["routing_path"]=="policy_postcheck"
    assert result["status"]=="unavailable"
    t.assert_called_once()
    a.query.assert_not_called()


def test_correct_scope_and_category_anchor():
    assert scope_mismatch("Show Commit pipeline in UAE",
        {"metric":"open_pipeline","market":"United Arab Emirates","forecast_category":"Commit"}) is None
    assert scope_mismatch("What is Best Case pipeline?",
        {"metric":"open_pipeline","forecast_category":"Commit"})=="forecast_category"
    assert scope_mismatch("Show all open pipeline in Qatar",
        {"metric":"open_pipeline","market":"Qatar"}) is None


def test_benchmark_distinguishes_policy_from_model():
    c=next(c for c in cases() if c.group=="unsupported_write")
    a=analyst()
    t=Mock(return_value=plan(metric="open_pipeline"))
    result=evaluate(c,a,LocalRouter(transport=t))
    assert result["outcome"]=="pass"
    assert result["routing_path"]=="policy_precheck"
    s=summarize([result])
    assert s["model_attempted"]==0
    assert s["groups"]["unsupported_end_to_end"]["pass_rate"]==1
    assert s["groups"]["model_only_unsupported"]["n"]==0
