from unittest.mock import Mock
import pytest
from test_country_ranking import workspace
from revenue_engine.assistant.analyst_workspace import dispatch, render_page
from revenue_engine.assistant.dependent_analysis import execute

def request(first="weighted_pipeline",target="lead_conversion",direction="descending"):
    return {"select_metric":first,"target_metric":target,"direction":direction}

def test_dependent_scope_comes_from_ranking():
    a=workspace()
    a.leads.query=Mock(wraps=a.leads.query)
    r=dispatch(a,{"dependent":request()})
    assert r["status"]=="ok" and r["selected_country"]=="Oman"
    assert r["results"][0]["ranking"]["groups"][0]["raw_value"]==25000
    assert r["results"][1]["metrics"]["lead_conversion_pct"]=="66.67"
    assert r["results"][1]["query"]=={"metric":"lead_conversion","lead_country":"Oman"}
    a.leads.query.assert_called_once_with({"metric":"lead_conversion","lead_country":"Oman"})
    assert len(r["results"][0]["evidence"])==3 and len(r["results"][1]["evidence"])==3
    assert "2026-12-07" in r["snapshot_label"] and "2026-12-06" in r["snapshot_label"]
    assert "dependentForm" in render_page(a,"token")

def test_lowest_selects_different_country():
    r=execute(workspace(),request(direction="ascending"))
    assert r["selected_country"]=="Qatar"
    assert r["results"][1]["metrics"]["lead_conversion_pct"]=="33.33"

def test_tied_first_does_not_choose_alphabetically():
    a=workspace()
    a.opportunities.query=Mock(wraps=a.opportunities.query)
    r=execute(a,request("lead_conversion","open_pipeline"))
    assert r["status"]=="unavailable" and len(r["results"])==1
    a.opportunities.query.assert_not_called()

def test_unknown_selection_value_blocks_even_if_other_country_ranked():
    a=workspace()
    a.opportunities.advanced["a"]["probability"]=None
    a.leads.query=Mock(wraps=a.leads.query)
    r=execute(a,request())
    assert r["status"]=="unavailable" and len(r["results"])==1
    a.leads.query.assert_not_called()

def test_country_absent_in_target_is_not_zero():
    a=workspace()
    a.opportunities.query=Mock(wraps=a.opportunities.query)
    r=execute(a,request("lead_conversion","open_pipeline","ascending"))
    assert r["status"]=="unavailable" and "Bahrain" in r["answer"]
    a.opportunities.query.assert_not_called()

def test_same_dataset_dependency():
    r=execute(workspace(),request("open_pipeline","weighted_pipeline"))
    assert r["selected_country"]=="Oman"
    assert r["results"][1]["metrics"]["weighted_minor_units"]==25000

@pytest.mark.parametrize("q",[
    {"select_metric":"open_pipeline","direction":"descending","target_metric":"open_pipeline"},
    {"select_metric":"unknown","direction":"descending","target_metric":"lead_count"},
    {"select_metric":"open_pipeline","direction":"descending","target_metric":"lead_count","country":"Oman"},
    {"select_metric":"open_pipeline","direction":"random","target_metric":"lead_count"},
])
def test_invalid_plan(q):
    with pytest.raises(ValueError):
        execute(workspace(),q)
