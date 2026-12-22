from unittest.mock import Mock
import pytest
from revenue_engine.assistant.advanced_query_router import explicit_scope, propose
from revenue_engine.assistant.local_router import LocalRouter
from revenue_engine.assistant.analyst_workspace import dispatch
from test_grounded_query import fixture

@pytest.mark.parametrize("question,expected",[
    ("How much weighted pipeline do we have in Oman for opportunities with at least 65% probability and a recorded next step?",
     {"metric":"weighted_pipeline","market":"Oman","probability_operator":"gte","probability_threshold":"65","next_step":"present"}),
    ("Show open pipeline in Qatar with probability above 80%.",
     {"metric":"open_pipeline","market":"Qatar","probability_operator":"gt","probability_threshold":"80"}),
    ("What is the open pipeline with no recorded next step?",
     {"metric":"open_pipeline","next_step":"missing"}),
    ("Give me weighted open pipeline with probability less than or equal to 25.5 percent.",
     {"metric":"weighted_pipeline","probability_operator":"lte","probability_threshold":"25.5"}),
    ("Show Commit open pipeline with probability exactly 50%.",
     {"metric":"open_pipeline","forecast_category":"Commit","probability_operator":"eq","probability_threshold":"50"}),
    ("Show open pipeline for opportunities without a next step.",
     {"metric":"open_pipeline","next_step":"missing"}),
])
def test_explicit_advanced_scope(question,expected):
    assert explicit_scope(question)==expected

def test_review_before_calculation_through_browser_dispatch():
    a=fixture()
    a.query=Mock(wraps=a.query)
    expected={"metric":"weighted_pipeline","market":"Oman","probability_operator":"gte","probability_threshold":"25","next_step":"present"}
    q="Show weighted pipeline in Oman with probability at least 25% and a recorded next step."
    transport=Mock(return_value={"decision":"query","query":expected})
    r=dispatch(a,{"question":q},LocalRouter(transport=transport))
    assert r["status"]=="confirmation_required" and r["query"]==expected
    assert r["evidence"]==[]
    a.query.assert_not_called()
    result=dispatch(a,{"query":r["query"]})
    assert result["metrics"]["weighted_minor_units"]==5000
    assert result["metrics"]["count"]==1

@pytest.mark.parametrize("wrong",[
    {"metric":"open_pipeline","market":"Oman","probability_operator":"gt","probability_threshold":"25"},
    {"metric":"weighted_pipeline","probability_operator":"gte","probability_threshold":"25"},
    {"metric":"weighted_pipeline","market":"Oman","probability_operator":"gte","probability_threshold":"20"},
    {"metric":"weighted_pipeline","market":"Oman","probability_operator":"gte","probability_threshold":"25","next_step":"missing"},
    {"metric":"weighted_pipeline","market":"Oman"},
])
def test_model_cannot_drop_or_change_scope(wrong):
    a=fixture()
    a.query=Mock()
    router=LocalRouter(transport=Mock(return_value={"decision":"query","query":wrong}))
    r=dispatch(a,{"question":"Show weighted pipeline in Oman with probability at least 25%."},router)
    assert r["status"]=="unavailable"
    a.query.assert_not_called()

@pytest.mark.parametrize("question",[
    "Show weighted pipeline in Egypt with probability at least 50%.",
    "Show weighted pipeline with probability above 50% and lead count.",
    "Show weighted pipeline with probability above 50% or next step missing.",
    "Show open pipeline with probability at least 50% this month.",
    "Show open pipeline with probability above 50% but exclude large deals.",
    "Show open pipeline with probability at least 50% and probability below 80%.",
    "Show open pipeline with probability above 101%.",
    "Show open pipeline by owner with probability above 50%.",
    "Show open pipeline without a next step and with a recorded next step.",
])
def test_unrepresented_constraints_decline_without_model(question):
    transport=Mock()
    r=dispatch(fixture(),{"question":question},LocalRouter(transport=transport))
    assert r["status"]=="unavailable"
    transport.assert_not_called()

def test_no_external_fallback():
    router=Mock()
    router.local_only=False
    r=propose(fixture(),"Show open pipeline with probability above 50%.",router)
    assert r["status"]=="unavailable" and r["plan_diagnostic"]=="local_ai_disabled"
    router._transport.assert_not_called()


@pytest.mark.parametrize("first",[
    {"decision":"unavailable","query":{}},
    {"decision":"query","query":{"metric":"open_pipeline","probability_operator":"gte","probability_threshold":"40"}},
    {"decision":"query","query":{"metric":"open_pipeline","probability_operator":"gt","probability_threshold":40}},
])
def test_one_bounded_correction_for_advanced_scalar(first):
    a=fixture()
    a.query=Mock()
    expected={"metric":"open_pipeline","probability_operator":"gt","probability_threshold":"40"}
    transport=Mock(side_effect=[first,{"decision":"query","query":expected}])
    r=dispatch(a,{"question":"Show open pipeline with probability greater than 40%."},LocalRouter(transport=transport))
    assert r["status"]=="confirmation_required" and r["query"]==expected
    assert r["model_attempts"]==2 and r["initial_plan_diagnostic"]
    assert transport.call_args_list[0].args==transport.call_args_list[1].args
    assert transport.call_args_list[0].kwargs["instructions"]!=transport.call_args_list[1].kwargs["instructions"]
    a.query.assert_not_called()

def test_advanced_retry_cannot_bypass_scope_validation():
    a=fixture()
    a.query=Mock()
    transport=Mock(return_value={"decision":"query","query":{"metric":"open_pipeline"}})
    r=dispatch(a,{"question":"Show open pipeline with probability greater than 40%."},LocalRouter(transport=transport))
    assert r["status"]=="unavailable" and r["model_attempts"]==2
    assert r["plan_diagnostic"]=="advanced_scope_mismatch"
    assert transport.call_count==2
    a.query.assert_not_called()

def test_advanced_transport_failure_is_not_retried():
    transport=Mock(side_effect=OSError("offline"))
    r=dispatch(fixture(),{"question":"Show open pipeline with probability greater than 40%."},LocalRouter(transport=transport))
    assert r["status"]=="unavailable" and r["plan_diagnostic"]=="advanced_model_response"
    assert transport.call_count==1
