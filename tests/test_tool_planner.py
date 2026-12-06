from unittest.mock import Mock
from types import SimpleNamespace
import pytest
from test_country_ranking import workspace
from revenue_engine.tool_planner import propose, compile_plan
from revenue_engine.composite_plan import execute

ROUTER=SimpleNamespace(local_only=True,model="qwen3:4b")

def test_ai_selects_distinct_tools_without_calculation():
    a=workspace()
    a.opportunities.query=Mock(wraps=a.opportunities.query)
    a.leads.query=Mock(wraps=a.leads.query)
    transport=Mock(return_value={"decision":"plan","operations":[
        {"kind":"ranking","metric":"weighted_pipeline","direction":"descending"},
        {"kind":"query","metric":"lead_count"}]})
    r=propose(a,"Order markets by weighted pipeline, plus the total lead count.",ROUTER,transport=transport)
    assert r["status"]=="confirmation_required" and r["as_of"] is None
    a.opportunities.query.assert_not_called(); a.leads.query.assert_not_called()
    result=execute(a,r["query"]["composite"])
    assert result["results"][0]["ranking"]["groups"][0]["group"]=="Oman"
    assert result["results"][1]["metrics"]["leads"]==10

def test_comparison_and_scalar_preserve_country_and_order():
    a=workspace()
    plan={"decision":"plan","operations":[{"kind":"comparison","metric":"lead_conversion","countries":["Qatar","Saudi Arabia"]},{"kind":"query","metric":"open_pipeline"}]}
    r=propose(a,"Lead conversion in Qatar versus Saudi Arabia, plus total open pipeline.",ROUTER,transport=Mock(return_value=plan))
    assert r["status"]=="confirmation_required"
    result=execute(a,r["query"]["composite"])
    assert result["results"][0]["comparison"]["groups"][1]["difference_from_first"]=="+33.33 pp"
    assert result["results"][1]["metrics"]["amount_minor_units"]==60000

@pytest.mark.parametrize("question",["Rank markets by weighted pipeline this month, plus lead count","Meetings and lead count","Delete Salesforce records and show lead count","Top 3 countries by weighted pipeline plus lead count"])
def test_unsupported_requests_never_call_model(question):
    transport=Mock()
    r=propose(workspace(),question,ROUTER,transport=transport)
    assert r["status"]=="unavailable"
    transport.assert_not_called()

def test_omitted_metric_and_invalid_fields_decline():
    a=workspace()
    plan={"decision":"plan","operations":[{"kind":"ranking","metric":"weighted_pipeline","direction":"descending"},{"kind":"query","metric":"lead_conversion"}]}
    assert propose(a,"Order markets by weighted pipeline plus lead count.",ROUTER,transport=Mock(return_value=plan))["status"]=="unavailable"
    plan["operations"][1]["country"]="Oman"
    with pytest.raises(ValueError):
        compile_plan(a,{"decision":"plan","operations":[{"kind":"ranking","metric":"weighted_pipeline","direction":"descending","country":"Oman"},plan["operations"][1]]})

def test_comparison_reversed_order_declines():
    plan={"decision":"plan","operations":[{"kind":"comparison","metric":"lead_conversion","countries":["Saudi Arabia","Qatar"]},{"kind":"query","metric":"open_pipeline"}]}
    assert propose(workspace(),"Lead conversion in Qatar versus Saudi Arabia plus open pipeline.",ROUTER,transport=Mock(return_value=plan))["status"]=="unavailable"
