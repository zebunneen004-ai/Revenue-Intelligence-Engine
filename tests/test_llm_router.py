from datetime import date
from unittest.mock import Mock
import pytest
from revenue_engine.grounded_query import Analyst
from revenue_engine.assistant.llm_router import OpenAIRouter, FIELDS, validate_plan
from revenue_engine.assistant.analyst_workspace import dispatch, render_page


def fixture():
    return Analyst({"as_of":"2026-12-02","currency":"USD"},
        {"open_pipeline_minor_units":12345,"status_counts":{"open":1}},
        [dict(opportunity_id="secret-record-id",account_id="x",owner_id="u",market="Qatar",
         status="open",amount_minor_units=12345,forecast_category="Commit",
         opportunity_type="New Customer",close_date=date(2026,12,3))],
        {"secret-record-id":{"probability":"90","next_step_present":False}})


def plan(**kwargs):
    return {"decision":"query",**dict.fromkeys(FIELDS),**kwargs}


def test_model_only_receives_question_and_answer_is_local():
    a=fixture()
    transport=Mock(return_value=plan(metric="open_pipeline",market="Qatar"))
    router=OpenAIRouter("fake-key",transport)
    result=router.ask(a,"How much open pipeline do we have in Qatar?")
    transport.assert_called_once_with("fake-key","How much open pipeline do we have in Qatar?")
    assert result["metrics"]["amount_minor_units"]==12345
    assert result["evidence"][0]["opportunity_id"]=="secret-record-id"
    assert "AI query interpretation" in result["interpreter"]
    assert "fake-key" not in render_page(a,"local-token",True)


def test_exact_match_bypasses_external_request():
    t=Mock()
    result=OpenAIRouter("fake-key",t).ask(fixture(),"What is our open pipeline?")
    assert result["metrics"]["count"]==1
    t.assert_not_called()


@pytest.mark.parametrize("bad",[
    plan(metric="open_pipeline",market="unknown"),
    plan(metric="duplicate_screen",market="Qatar"),
    plan(metric="open_pipeline",priority="high"),
    plan(metric="open_pipeline",amount=999),
    plan(decision="unavailable",metric="open_pipeline"),
    plan(metric=None),
])
def test_invalid_plans_fail_closed(bad):
    with pytest.raises(ValueError):
        validate_plan(bad)
    result=OpenAIRouter("fake-key",Mock(return_value=bad)).ask(fixture(),"arbitrary question")
    assert result["status"]=="unavailable" and result["evidence"]==[]


def test_unavailable_and_provider_failure():
    a=fixture()
    assert OpenAIRouter("fake-key",Mock(return_value=plan(decision="unavailable"))).ask(a,"historical revenue")["status"]=="unavailable"
    r=OpenAIRouter("fake-key",Mock(side_effect=OSError("secret detail"))).ask(a,"unrecognised")
    assert r["status"]=="unavailable" and "secret detail" not in r["answer"]
