from unittest.mock import Mock
import pytest
from revenue_engine.assistant.derived_query_router import explicit_scope
from revenue_engine.assistant.analyst_workspace import dispatch
from revenue_engine.assistant.local_router import LocalRouter
from test_country_ranking import workspace

@pytest.mark.parametrize("question,expected",[
    ("What is our average open deal value?",{"metric":"average_open_deal"}),
    ("Give me the mean opportunity size in Oman.",{"metric":"average_open_deal","country":"Oman"}),
    ("Show weighted pipeline per captured lead in Qatar.",{"metric":"weighted_pipeline_per_lead","country":"Qatar"}),
    ("Calculate open pipeline divided by the number of leads overall.",{"metric":"open_pipeline_per_lead"}),
    ("What is our weighted open pipeline per lead across all captured countries?",{"metric":"weighted_pipeline_per_lead"}),
])
def test_derived_scope(question,expected):
    assert explicit_scope(question)==expected

def test_proposal_does_not_calculate_until_confirmed():
    a=workspace()
    a.opportunities.query=Mock(wraps=a.opportunities.query)
    a.leads.query=Mock(wraps=a.leads.query)
    expected={"metric":"weighted_pipeline_per_lead","country":"Oman"}
    t=Mock(return_value={"decision":"query","query":expected})
    r=dispatch(a,{"question":"Show weighted pipeline per captured lead in Oman."},LocalRouter(transport=t))
    assert r["status"]=="confirmation_required" and r["query"]=={"derived":expected}
    assert r["evidence"]==[] and "metrics" not in r
    a.opportunities.query.assert_not_called()
    a.leads.query.assert_not_called()
    result=dispatch(a,r["query"])
    assert result["metrics"]["ratio_minor_units"]==8333

@pytest.mark.parametrize("question",[
    "Rank countries by weighted pipeline per lead.",
    "Compare average open deal values in Oman and Qatar.",
    "Show weighted pipeline per lead in Egypt.",
    "Show weighted pipeline per lead in Oman this month.",
    "Show weighted pipeline per lead in Oman and Qatar.",
    "Show weighted pipeline per lead with probability above 50%.",
    "Show weighted pipeline per lead in Oman and open pipeline.",
    "Show weighted pipeline per lead overall in Oman.",
    "Show weighted pipeline divided by lead count by country.",
])
def test_unsupported_scope_is_not_partially_answered(question):
    t=Mock()
    r=dispatch(workspace(),{"question":question},LocalRouter(transport=t))
    assert r["status"]=="unavailable"
    t.assert_not_called()

def test_wrong_model_scope_rejected_then_corrected():
    a=workspace()
    expected={"metric":"weighted_pipeline_per_lead","country":"Oman"}
    t=Mock(side_effect=[{"decision":"query","query":{"metric":"weighted_pipeline_per_lead"}},
                        {"decision":"query","query":expected}])
    r=dispatch(a,{"question":"Show weighted pipeline per lead in Oman."},LocalRouter(transport=t))
    assert r["status"]=="confirmation_required" and r["query"]["derived"]==expected
    assert r["model_attempts"]==2

def test_no_acceptance_of_wrong_denominator():
    t=Mock(return_value={"decision":"query","query":{"metric":"average_open_deal","country":"Oman"}})
    r=dispatch(workspace(),{"question":"Show weighted pipeline per lead in Oman."},LocalRouter(transport=t))
    assert r["status"]=="unavailable" and t.call_count==2
