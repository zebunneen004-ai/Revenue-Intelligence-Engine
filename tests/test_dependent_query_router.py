from unittest.mock import Mock
import pytest
from test_country_ranking import workspace
from revenue_engine.assistant.dependent_query_router import explicit_scope
from revenue_engine.assistant.analyst_workspace import dispatch
from revenue_engine.assistant.local_router import LocalRouter

@pytest.mark.parametrize("question,expected",[
    ("Which country has the highest weighted pipeline, and what is its lead conversion rate?",
     {"select_metric":"weighted_pipeline","direction":"descending","target_metric":"lead_conversion"}),
    ("Find the market with the lowest open pipeline, then show its lead count.",
     {"select_metric":"open_pipeline","direction":"ascending","target_metric":"lead_count"}),
    ("Calculate weighted pipeline for the country with the lowest lead conversion rate.",
     {"select_metric":"lead_conversion","direction":"ascending","target_metric":"weighted_pipeline"}),
    ("Rank countries by lead count highest to lowest; then show weighted pipeline for the first-ranked country.",
     {"select_metric":"lead_count","direction":"descending","target_metric":"weighted_pipeline"}),
])
def test_scope(question,expected):
    assert explicit_scope(question)==expected

def test_dependency_proposed_without_running_either_step():
    a=workspace()
    a.opportunities.query=Mock(wraps=a.opportunities.query)
    a.leads.query=Mock(wraps=a.leads.query)
    q={"select_metric":"weighted_pipeline","direction":"descending","target_metric":"lead_conversion"}
    model=Mock(return_value={"decision":"query","query":q})
    r=dispatch(a,{"question":"Which country has the highest weighted pipeline, and what is its lead conversion rate?"},LocalRouter(transport=model))
    assert r["status"]=="confirmation_required" and r["query"]=={"dependent":q}
    assert r["evidence"]==[] and "results" not in r
    a.opportunities.query.assert_not_called()
    a.leads.query.assert_not_called()
    result=dispatch(a,r["query"])
    assert result["selected_country"]=="Oman"
    assert result["results"][1]["metrics"]["lead_conversion_pct"]=="66.67"

@pytest.mark.parametrize("question",[
    "Which country has the highest weighted pipeline this month, and what is its lead conversion rate?",
    "Find the country with the highest open pipeline excluding Oman, then show its lead count.",
    "Calculate weighted pipeline for the country with the lowest lead conversion rate and show lead count.",
    "Which country has the highest weighted pipeline, and what is its weighted pipeline per lead?",
    "Which country has the highest open pipeline, and what is its open pipeline?",
])
def test_extra_conditions_or_invalid_dependency_declined(question):
    model=Mock()
    r=dispatch(workspace(),{"question":question},LocalRouter(transport=model))
    assert r["status"]=="unavailable"
    model.assert_not_called()

def test_no_implicit_dependency_from_independent_question():
    with pytest.raises(ValueError):
        explicit_scope("Find the country with the highest open pipeline, then show lead count.")

def test_retry_cannot_reverse_dependency():
    q={"select_metric":"lead_count","direction":"descending","target_metric":"weighted_pipeline"}
    model=Mock(return_value={"decision":"query","query":q})
    r=dispatch(workspace(),{"question":"Find the country with the highest weighted pipeline, then show its lead count."},LocalRouter(transport=model))
    assert r["status"]=="unavailable" and model.call_count==2

def test_retry_preserves_dependency():
    good={"select_metric":"weighted_pipeline","direction":"ascending","target_metric":"lead_conversion"}
    wrong={**good,"direction":"descending"}
    model=Mock(side_effect=[{"decision":"query","query":wrong},{"decision":"query","query":good}])
    r=dispatch(workspace(),{"question":"Find the country with the lowest weighted pipeline, then show its lead conversion rate."},LocalRouter(transport=model))
    assert r["status"]=="confirmation_required" and r["query"]["dependent"]==good
    assert r["model_attempts"]==2
