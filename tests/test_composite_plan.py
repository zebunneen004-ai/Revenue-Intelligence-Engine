from unittest.mock import Mock
import pytest
from test_country_ranking import workspace
from revenue_engine.analyst_workspace import dispatch
from revenue_engine.composite_plan import execute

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
