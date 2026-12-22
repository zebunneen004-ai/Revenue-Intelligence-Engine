from unittest.mock import Mock
import pytest
from test_country_ranking import workspace
from revenue_engine.assistant.analyst_workspace import dispatch
from revenue_engine.assistant.composite_plan import execute

def test_composite_rank_and_scalar_review_then_execute():
    a=workspace()
    a.opportunities.query=Mock(wraps=a.opportunities.query)
    a.leads.query=Mock(wraps=a.leads.query)
    p=dispatch(a,{"question":"Rank countries by open pipeline closing this month; How many leads do we have?"})
    assert p["status"]=="confirmation_required" and p["as_of"] is None
    a.opportunities.query.assert_not_called()
    a.leads.query.assert_not_called()
    r=dispatch(a,{"composite":p["query"]["composite"]})
    assert len(r["results"])==2
    assert r["results"][0]["ranking"]["groups"][0]["value"]=="USD 100.00"
    assert r["results"][1]["metrics"]["leads"]==10

def test_composite_rank_and_forecast_comparison():
    a=workspace()
    p=dispatch(a,{"question":"Rank countries by lead conversion rate; Compare Commit and Best Case pipeline for this month."})
    assert p["status"]=="confirmation_required"
    r=dispatch(a,{"composite":p["query"]["composite"]})
    assert r["results"][0]["ranking"]["groups"][0]["value"]=="66.67%"
    assert r["results"][1]["comparison"]["groups"][0]["value"]=="USD 100.00"
    assert r["results"][1]["comparison"]["groups"][1]["value"]=="USD 0.00"

def test_invalid_second_step_does_not_calculate_first():
    a=workspace()
    a.opportunities.query=Mock(wraps=a.opportunities.query)
    with pytest.raises(ValueError):
        execute(a,[{"kind":"query","request":{"metric":"open_pipeline"}},{"kind":"ranking","request":{"metric":"lead_conversion","direction":"descending","period":"past_due"}}])
    a.opportunities.query.assert_not_called()

def test_unsupported_clause_declines_whole_plan():
    a=workspace()
    a.opportunities.query=Mock(wraps=a.opportunities.query)
    p=dispatch(a,{"question":"What is our open pipeline?; Rank countries by lead conversion rate this month"})
    assert p["status"]=="unavailable"
    a.opportunities.query.assert_not_called()


@pytest.mark.parametrize("question",[
    "Rank countries by open pipeline closing this month and then how many leads do we have?",
    "Rank countries by open pipeline closing this month. Also, how many leads do we have?",
    "Rank countries by open pipeline closing this month. How many leads do we have?",
    "Rank countries by open pipeline closing this month, and how many leads do we have?",
])
def test_natural_independent_clauses(question):
    a=workspace()
    a.opportunities.query=Mock(wraps=a.opportunities.query)
    a.leads.query=Mock(wraps=a.leads.query)
    p=dispatch(a,{"question":question})
    assert p["status"]=="confirmation_required"
    a.opportunities.query.assert_not_called()
    a.leads.query.assert_not_called()
    r=dispatch(a,{"composite":p["query"]["composite"]})
    assert r["results"][0]["ranking"]["groups"][0]["value"]=="USD 100.00"
    assert r["results"][1]["metrics"]["leads"]==10

@pytest.mark.parametrize("question",[
    "Compare Commit and Best Case pipeline for this month.",
    "Show open and weighted pipeline in Saudi Arabia.",
    "Compare lead conversion in Saudi Arabia and Qatar.",
    "What is our open pipeline?",
])
def test_preserve_single_intent_and_compound_metric_requests(question):
    from revenue_engine.assistant.composite_plan import is_composite_question
    assert not is_composite_question(question)

def test_natural_ambiguous_clause_declines_entire_plan():
    a=workspace()
    a.opportunities.query=Mock(wraps=a.opportunities.query)
    r=dispatch(a,{"question":"What is our open pipeline? Also rank countries by lead conversion rate this month."})
    assert r["status"]=="unavailable" and r["evidence"]==[]
    a.opportunities.query.assert_not_called()

def test_natural_three_operation_plan():
    a=workspace()
    r=dispatch(a,{"question":"Rank countries by weighted pipeline and then what is our lead conversion percentage? Also which opportunities are overdue?"})
    assert r["status"]=="confirmation_required"
    assert [x["kind"] for x in r["query"]["composite"]]==["ranking","query","query"]
    assert [x["request"]["metric"] for x in r["query"]["composite"]]==["weighted_pipeline","lead_conversion","review_queue"]
