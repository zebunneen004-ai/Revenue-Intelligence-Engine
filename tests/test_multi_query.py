from unittest.mock import Mock
from types import SimpleNamespace
import pytest
from revenue_engine.assistant.multi_query import propose, execute
from revenue_engine.assistant.analyst_workspace import dispatch

def fixture():
    a=Mock()
    a.base.side_effect=lambda q:{"query":q,"source":"synthetic","as_of":"2026-12-07","currency":"USD"}
    a.unavailable.side_effect=lambda message:{"status":"unavailable","answer":message,"evidence":[]}
    a.query.side_effect=lambda q:{**a.base(q),"status":"ok","metrics":{"count":1},"evidence":[]}
    return a

def test_multi_plan_review_and_execution():
    a=fixture()
    queries=[{"metric":"open_pipeline","market":"Saudi Arabia"},{"metric":"weighted_pipeline","market":"Saudi Arabia"}]
    transport=Mock(return_value={"decision":"query","queries":queries})
    r=propose(a,"Show open and weighted pipeline in Saudi Arabia",SimpleNamespace(local_only=True,model="qwen3:4b"),transport=transport)
    assert r["status"]=="confirmation_required"
    a.query.assert_not_called()
    result=dispatch(a,{"plan":r["query"]["plan"]})
    assert len(result["results"])==2 and a.query.call_count==2
    assert result["evidence"]==[]

def test_invalid_second_query_never_runs_first():
    a=fixture()
    with pytest.raises(ValueError):
        execute(a,[{"metric":"open_pipeline"},{"metric":"delete"}])
    a.query.assert_not_called()

def test_explicit_market_omission_declines():
    a=fixture()
    transport=Mock(return_value={"decision":"query","queries":[{"metric":"open_pipeline"},{"metric":"weighted_pipeline"}]})
    assert propose(a,"Open and weighted pipeline in UAE",SimpleNamespace(local_only=True,model="qwen3:4b"),transport=transport)["status"]=="unavailable"
    a.query.assert_not_called()

def test_unsupported_request_never_calls_model():
    a=fixture()
    transport=Mock()
    assert propose(a,"Show meetings and pipeline",SimpleNamespace(local_only=True,model="qwen3:4b"),transport=transport)["status"]=="unavailable"
    transport.assert_not_called()


@pytest.mark.parametrize("question",[
    "Give me the total lead count and lead conversion rate.",
    "Show me the open pipeline and weighted pipeline in Saudi Arabia.",
    "Show me our total open pipeline, weighted pipeline and lead conversion rate.",
    "Show open and weighted pipeline in Saudi Arabia",
])
def test_normal_ask_dispatches_multi_metric_questions(question, monkeypatch):
    import revenue_engine.assistant.analyst_workspace as workspace
    planner=Mock(return_value={"status":"confirmation_required"})
    monkeypatch.setattr(workspace,"propose_plan",planner)
    a=fixture()
    router=SimpleNamespace(local_only=True,model="qwen3:4b")
    assert dispatch(a,{"question":question,"context":[]},router)["status"]=="confirmation_required"
    planner.assert_called_once_with(a,question,router)
    a.query.assert_not_called()

def test_weighted_open_pipeline_is_one_metric():
    from revenue_engine.assistant.multi_query import is_multi_question
    assert not is_multi_question("What is the weighted open pipeline in Saudi Arabia?")

def test_model_partial_country_filter_declines():
    a=fixture()
    transport=Mock(return_value={"decision":"query","queries":[
        {"metric":"open_pipeline","market":"Saudi Arabia"},{"metric":"weighted_pipeline"}]})
    r=propose(a,"Show open and weighted pipeline in Saudi Arabia",SimpleNamespace(local_only=True,model="qwen3:4b"),transport=transport)
    assert r["status"]=="unavailable"
    a.query.assert_not_called()

def test_model_extra_metric_cannot_replace_explicit_metric():
    a=fixture()
    transport=Mock(return_value={"decision":"query","queries":[
        {"metric":"weighted_pipeline"},{"metric":"review_queue"}]})
    r=propose(a,"Show open and weighted pipeline",SimpleNamespace(local_only=True,model="qwen3:4b"),transport=transport)
    assert r["status"]=="unavailable"
    a.query.assert_not_called()

def test_recognized_multi_question_without_local_model_declines():
    a=fixture()
    assert dispatch(a,{"question":"Show open and weighted pipeline"})["status"]=="unavailable"
    a.query.assert_not_called()


def real_workspace():
    from datetime import date, datetime
    from revenue_engine.grounded_query import Analyst
    from revenue_engine.lead_workspace import CommercialWorkspace, LeadAnalyst
    rows=[dict(opportunity_id="demo-opp",account_id="demo-account",owner_id="demo-owner",
               market="Saudi Arabia",status="open",amount_minor_units=20000,
               forecast_category="Commit",opportunity_type="New Customer",close_date=date(2026,12,20))]
    opp=Analyst({"as_of":"2026-12-07","currency":"USD"},
        {"open_pipeline_minor_units":20000,"status_counts":{"open":1}},rows,
        {"demo-opp":{"probability":"50","next_step_present":True}})
    leads=LeadAnalyst([
        {"lead_id":"demo-lead-a","created_date_gst":"2026-12-05","is_converted":True,
         "converted_opportunity_id":None,"country":"Saudi Arabia","lead_source":"Other","owner_id":"demo-owner"},
        {"lead_id":"demo-lead-b","created_date_gst":"2026-12-05","is_converted":False,
         "converted_opportunity_id":None,"country":"Saudi Arabia","lead_source":"Other","owner_id":"demo-owner"},
        ],datetime.fromisoformat("2026-12-06T12:00:00+04:00"),{"limitations":[]})
    return CommercialWorkspace(opp,leads)

@pytest.mark.parametrize("question,queries,expected",[
    ("Give me the total lead count and lead conversion rate.",
     [{"metric":"lead_count","lead_country":None},{"metric":"lead_conversion","lead_period":None}],
     ["2 leads in the selected creation cohort.","Lead conversion: 50.00% (1 of 2 leads)."]),
    ("Show me our total open pipeline, weighted pipeline and lead conversion rate.",
     [{"metric":"open_pipeline","lead_period":None},{"metric":"weighted_pipeline","period":None},
      {"metric":"lead_conversion","market":None}],
     ["Matching open pipeline is USD 200.00 across 1 opportunities.",
      "Weighted pipeline is USD 100.00 across 1 matching open opportunities.",
      "Lead conversion: 50.00% (1 of 2 leads)."])
])
def test_real_analyst_multi_domain_plan(question,queries,expected):
    a=real_workspace()
    transport=Mock(return_value={"decision":"query","queries":queries})
    r=propose(a,question,SimpleNamespace(local_only=True,model="qwen3:4b"),transport=transport)
    assert r["status"]=="confirmation_required"
    assert r["evidence"]==[] and "results" not in r
    result=execute(a,r["query"]["plan"])
    assert [item["answer"] for item in result["results"]]==expected
    assert [item["as_of"] for item in result["results"]]==[
        "2026-12-06" if q["metric"].startswith("lead_") else "2026-12-07" for q in queries]
    assert [len(item["evidence"]) for item in result["results"]]==[
        2 if q["metric"].startswith("lead_") else 1 for q in queries]

def test_non_null_foreign_filter_is_never_dropped():
    a=real_workspace()
    transport=Mock(return_value={"decision":"query","queries":[
        {"metric":"lead_count","market":"Saudi Arabia"},{"metric":"lead_conversion"}]})
    r=propose(a,"Give me lead count and lead conversion",SimpleNamespace(local_only=True,model="qwen3:4b"),transport=transport)
    assert r["status"]=="unavailable" and r["plan_diagnostic"]=="query_contract"

def test_lead_only_schema_excludes_opportunity_filters():
    from revenue_engine.assistant.multi_query import plan_schema
    props=plan_schema(["lead_count","lead_conversion"])["properties"]["queries"]["items"]["properties"]
    assert "market" not in props and "period" not in props
    assert props["metric"]["enum"]==["lead_count","lead_conversion"]

def test_model_failure_is_distinct_from_invalid_query():
    a=real_workspace()
    r=propose(a,"Give me lead count and lead conversion",SimpleNamespace(local_only=True,model="qwen3:4b"),
              transport=Mock(side_effect=ValueError("synthetic transport failure")))
    assert r["status"]=="unavailable" and r["plan_diagnostic"]=="model_response"


@pytest.mark.parametrize("country",["United Arab Emirates","Saudi Arabia"])
def test_shared_country_compiles_to_correct_dataset_fields(country):
    from revenue_engine.assistant.multi_query import normalize_model_queries, plan_schema
    props=plan_schema(["weighted_pipeline","lead_conversion"])["properties"]["queries"]["items"]["properties"]
    assert "country" in props and "market" not in props and "lead_country" not in props
    queries=normalize_model_queries([{"metric":"weighted_pipeline","country":country},
                                    {"metric":"lead_conversion","country":country}])
    assert queries==[{"metric":"weighted_pipeline","market":country},
                     {"metric":"lead_conversion","lead_country":country}]

def test_country_conflict_rejected():
    from revenue_engine.assistant.multi_query import normalize_model_queries
    with pytest.raises(ValueError):
        normalize_model_queries([{"metric":"lead_conversion","country":"Saudi Arabia","market":"United Arab Emirates"}])

def test_mixed_country_plan_and_dates_on_real_analysts():
    a=real_workspace()
    transport=Mock(return_value={"decision":"query","queries":[
        {"metric":"weighted_pipeline","country":"Saudi Arabia"},
        {"metric":"lead_conversion","country":"Saudi Arabia"}]})
    r=propose(a,"Show weighted pipeline and lead conversion rate in Saudi Arabia",
              SimpleNamespace(local_only=True,model="qwen3:4b"),transport=transport)
    assert r["status"]=="confirmation_required" and r["as_of"] is None
    assert "2026-12-07" in r["snapshot_label"] and "2026-12-06" in r["snapshot_label"]
    result=execute(a,r["query"]["plan"])
    assert result["as_of"] is None
    assert [x["as_of"] for x in result["results"]]==["2026-12-07","2026-12-06"]
    assert [x["metrics"]["count"] if x["currency"] else x["metrics"]["leads"] for x in result["results"]]==[1,2]

def test_lead_only_parent_date_is_lead_capture():
    a=real_workspace()
    r=execute(a,[{"metric":"lead_count"},{"metric":"lead_conversion"}])
    assert r["as_of"]=="2026-12-06" and r["currency"] is None
