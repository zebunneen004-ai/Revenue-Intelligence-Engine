from unittest.mock import Mock
from types import SimpleNamespace
import pytest
from test_country_ranking import workspace
from revenue_engine.assistant.tool_planner import propose, compile_plan
from revenue_engine.assistant.composite_plan import execute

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


@pytest.mark.parametrize("question,metric,other,country",[
    ("Overall open pipeline and lead conversion in Oman.","open_pipeline","lead_conversion","Oman"),
    ("Company-wide lead count and weighted pipeline in Qatar.","lead_count","weighted_pipeline","Qatar"),
    ("Global lead-to-opportunity rate, plus open pipeline in Qatar.","lead_to_opportunity","open_pipeline","Qatar"),
])
def test_explicit_overall_scope_cannot_be_silently_narrowed(question,metric,other,country):
    plan={"decision":"plan","operations":[{"kind":"query","metric":metric,"country":country},{"kind":"query","metric":other,"country":country}]}
    r=propose(workspace(),question,ROUTER,transport=Mock(return_value=plan))
    assert r["status"]=="unavailable" and r["plan_diagnostic"]=="overall_scope"
    del plan["operations"][0]["country"]
    r=propose(workspace(),question,ROUTER,transport=Mock(return_value=plan))
    assert r["status"]=="confirmation_required"

def test_direct_country_qualifier_is_not_an_overall_conflict():
    plan={"decision":"plan","operations":[{"kind":"query","metric":"lead_count","country":"Oman"},{"kind":"query","metric":"weighted_pipeline","country":"Qatar"}]}
    r=propose(workspace(),"Overall lead count in Oman, plus weighted pipeline in Qatar.",ROUTER,transport=Mock(return_value=plan))
    assert r["status"]=="confirmation_required"

def test_model_decline_and_invalid_contract_diagnostics():
    a=workspace()
    q="Lead count and open pipeline."
    for plan,reason in [({"decision":"unavailable","operations":[]},"model_declined"),({"decision":"plan","operations":[]},"query_contract")]:
        r=propose(a,q,ROUTER,transport=Mock(return_value=plan))
        assert r["status"]=="unavailable" and r["plan_diagnostic"]==reason
    r=propose(a,q,ROUTER,transport=Mock(side_effect=OSError("offline")))
    assert r["plan_diagnostic"]=="model_response"

def test_one_correction_revalidates_before_calculation():
    a=workspace()
    a.opportunities.query=Mock(side_effect=AssertionError("No calculation before confirmation"))
    a.leads.query=Mock(side_effect=AssertionError("No calculation before confirmation"))
    bad={"decision":"plan","operations":[{"kind":"comparison","metric":"lead_conversion","country":"Oman"},{"kind":"query","metric":"weighted_pipeline","country":"Qatar"}]}
    good={"decision":"plan","operations":[{"kind":"query","metric":"lead_conversion","country":"Oman"},{"kind":"query","metric":"weighted_pipeline","country":"Qatar"}]}
    transport=Mock(side_effect=[bad,good])
    r=propose(a,"Lead conversion in Oman plus weighted pipeline in Qatar.",ROUTER,transport=transport)
    assert r["status"]=="confirmation_required" and r["initial_plan_diagnostic"]=="query_contract"
    assert r["correction_attempted"] and transport.call_count==2
    assert transport.call_args_list[0].args==transport.call_args_list[1].args
    assert transport.call_args_list[0].kwargs["instructions"]!=transport.call_args_list[1].kwargs["instructions"]
    a.opportunities.query.assert_not_called()
    a.leads.query.assert_not_called()

def test_independent_total_cannot_become_ranking():
    plan={"decision":"plan","operations":[{"kind":"ranking","metric":"open_pipeline","direction":"descending"},{"kind":"ranking","metric":"lead_conversion","direction":"descending"}]}
    transport=Mock(return_value=plan)
    r=propose(workspace(),"Rank countries by open pipeline alongside total lead conversion.",ROUTER,transport=transport)
    assert r["status"]=="unavailable" and r["plan_diagnostic"]=="clause_scope"
    assert transport.call_count==2

def test_swapped_country_scopes_are_rejected_even_if_union_matches():
    plan={"decision":"plan","operations":[{"kind":"query","metric":"lead_count","country":"Qatar"},{"kind":"query","metric":"open_pipeline","country":"Oman"}]}
    r=propose(workspace(),"Lead count in Oman plus open pipeline in Qatar.",ROUTER,transport=Mock(return_value=plan))
    assert r["status"]=="unavailable" and r["plan_diagnostic"]=="clause_scope"

def test_correction_never_bypasses_original_scope():
    bad={"decision":"plan","operations":[]}
    wrong={"decision":"plan","operations":[{"kind":"query","metric":"lead_count","country":"Oman"},{"kind":"query","metric":"open_pipeline","country":"Qatar"}]}
    transport=Mock(side_effect=[bad,wrong])
    r=propose(workspace(),"Overall lead count plus open pipeline in Qatar.",ROUTER,transport=transport)
    assert r["status"]=="unavailable" and r["plan_diagnostic"]=="overall_scope"
    assert r["initial_plan_diagnostic"]=="query_contract" and transport.call_count==2

@pytest.mark.parametrize("question,operations",[
    ("Rank countries by lead conversion in descending order; rank countries by open pipeline in ascending order.",
     [{"kind":"ranking","metric":"lead_conversion","direction":"descending"},{"kind":"ranking","metric":"open_pipeline","direction":"ascending"}]),
    ("Compare lead conversion across Oman and Qatar in that order; show overall weighted pipeline.",
     [{"kind":"comparison","metric":"lead_conversion","countries":["Oman","Qatar"]},{"kind":"query","metric":"weighted_pipeline"}]),
    ("Compare Oman with Qatar by open pipeline; compare Qatar with Oman by lead count.",
     [{"kind":"comparison","metric":"open_pipeline","countries":["Oman","Qatar"]},{"kind":"comparison","metric":"lead_count","countries":["Qatar","Oman"]}]),
])
def test_operation_local_scope_not_overridden_by_global_order(question,operations):
    transport=Mock(return_value={"decision":"plan","operations":operations})
    r=propose(workspace(),question,ROUTER,transport=transport)
    assert r["status"]=="confirmation_required" and transport.call_count==1

def test_wrong_local_order_is_still_rejected():
    plan={"decision":"plan","operations":[{"kind":"comparison","metric":"open_pipeline","countries":["Oman","Qatar"]},{"kind":"comparison","metric":"lead_count","countries":["Oman","Qatar"]}]}
    r=propose(workspace(),"Compare Oman with Qatar by open pipeline; compare Qatar with Oman by lead count.",ROUTER,transport=Mock(return_value=plan))
    assert r["status"]=="unavailable" and r["plan_diagnostic"]=="clause_scope"

def test_wrong_local_ranking_direction_is_still_rejected():
    plan={"decision":"plan","operations":[{"kind":"ranking","metric":"open_pipeline","direction":"ascending"},{"kind":"ranking","metric":"lead_count","direction":"ascending"}]}
    r=propose(workspace(),"Rank countries by open pipeline ascending; rank countries by lead count descending.",ROUTER,transport=Mock(return_value=plan))
    assert r["status"]=="unavailable" and r["plan_diagnostic"]=="clause_scope"

@pytest.mark.parametrize("question",[
    "Show weighted pipeline and lead count but skip deals missing next steps.",
    "Give open pipeline and lead count for probabilities above 60 percent.",
    "Show open pipeline per lead for each market.",
    "Rank countries by lead count and give weighted pipeline for the highest-ranked market.",
    "Show open pipeline and lead count by product.",
    "Compare lead conversion and weighted pipeline but leave out Oman.",
    "Show weighted pipeline divided by lead count.",
])
def test_known_unrepresentable_constraint_is_blocked_before_model(question):
    transport=Mock()
    r=propose(workspace(),question,ROUTER,transport=transport)
    assert r["status"]=="unavailable" and r["plan_diagnostic"]=="policy_scope"
    transport.assert_not_called()
