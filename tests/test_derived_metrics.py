from unittest.mock import Mock
import pytest
from test_country_ranking import workspace
from test_grounded_query import fixture
from revenue_engine.assistant.derived_metrics import execute, rounded_ratio
from revenue_engine.assistant.analyst_workspace import dispatch, render_page

def test_average_open_deal():
    r=execute(fixture(),{"metric":"average_open_deal"})
    assert r["metrics"]["numerator_minor_units"]==30001
    assert r["metrics"]["denominator_count"]==2
    assert r["metrics"]["ratio_minor_units"]==15001
    assert len(r["evidence"])==2
    assert r["answer"].endswith("per opportunity.")

def test_cross_snapshot_country_ratio():
    a=workspace()
    r=dispatch(a,{"derived":{"metric":"weighted_pipeline_per_lead","country":"Oman"}})
    assert r["metrics"]["numerator_minor_units"]==25000
    assert r["metrics"]["denominator_count"]==3
    assert r["metrics"]["ratio_minor_units"]==8333
    assert r["metrics"]["snapshot_dates"]=={"opportunity":"2026-12-07","lead":"2026-12-06"}
    assert len([x for x in r["evidence"] if x["dataset"]=="opportunity"])==2
    assert len([x for x in r["evidence"] if x["dataset"]=="lead"])==3

def test_overall_ratio_and_missing_values():
    a=workspace()
    assert execute(a,{"metric":"open_pipeline_per_lead"})["metrics"]["ratio_minor_units"]==6000
    a.opportunities.advanced["a"]["probability"]=None
    assert execute(a,{"metric":"weighted_pipeline_per_lead"})["status"]=="unavailable"
    a.leads.query=Mock(return_value={"status":"ok","metrics":{"leads":0},"evidence":[]})
    r=execute(a,{"metric":"open_pipeline_per_lead"})
    assert r["status"]=="unavailable" and r["metrics"]["ratio_minor_units"] is None

@pytest.mark.parametrize("q",[{"metric":"unknown"},{"metric":"open_pipeline_per_lead","country":"Bahrain"},{"metric":"average_open_deal","country":None},{"metric":"average_open_deal","period":"all"}])
def test_invalid_scope(q):
    with pytest.raises(ValueError):
        execute(workspace(),q)

def test_no_lead_snapshot_and_rounding():
    with pytest.raises(ValueError):
        execute(fixture(),{"metric":"open_pipeline_per_lead"})
    assert rounded_ratio(-5,2)==-3 and rounded_ratio(5,2)==3
    assert "derivedForm" in render_page(workspace(),"test")


def test_missing_opportunity_contract_preserves_lead_workspace():
    from test_analytical_comparison import workspace as lead_only_workspace
    from revenue_engine.assistant.derived_metrics import config
    a=lead_only_workspace()
    assert config(a)=={}
    page=render_page(a,"test")
    assert '"derived": {}' in page
    with pytest.raises(ValueError):
        execute(a,{"metric":"average_open_deal"})
