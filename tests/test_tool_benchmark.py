from unittest.mock import Mock
from test_country_ranking import workspace
from revenue_engine.assistant.tool_benchmark import CASES, Case, query, comparison, rank, score, run

def test_unique_reference_cases_and_counts():
    assert len({c.id for c in CASES})==len(CASES)==32
    assert sum(c.expected is not None for c in CASES)==20

def test_order_independent_but_comparison_baseline_matters():
    steps=[comparison("lead_conversion","Qatar","Oman"),query("open_pipeline")]
    case=Case("T","test",steps)
    def response(p): return {"status":"confirmation_required","query":{"composite":p}}
    assert score(case,response(list(reversed(steps))))=="correct_plan"
    assert score(case,response([comparison("lead_conversion","Oman","Qatar"),steps[1]]))=="wrong_plan"
    assert score(case,response([steps[0]]))=="wrong_plan"
    assert score(case,{"status":"unavailable"})=="supported_declined"
    assert score(Case("U","test",None),response(steps))=="unsupported_accepted"
    assert score(Case("U","test",None),{"status":"unavailable"},True)=="transport_error"

def test_benchmark_does_not_execute_calculations():
    a=workspace()
    a.opportunities.query=Mock(side_effect=AssertionError("Must not calculate"))
    a.leads.query=Mock(side_effect=AssertionError("Must not calculate"))
    cases=(Case("S","Order markets by open pipeline plus total lead count.",[rank("open_pipeline"),query("lead_count")]),
           Case("U","Show meetings and lead count.",None))
    model=Mock(return_value={"decision":"plan","operations":[{"kind":"ranking","metric":"open_pipeline","direction":"descending"},{"kind":"query","metric":"lead_count"}]})
    r=run(a,"qwen3:4b",transport=model,cases=cases)
    assert r["supported_correct"]==1 and r["unsupported_declined"]==1
    assert r["rows"][0]["model_calls"]==1 and r["rows"][1]["model_calls"]==0
    a.opportunities.query.assert_not_called()
    a.leads.query.assert_not_called()

def test_transport_failure_is_not_a_correct_decline():
    case=Case("S","Order markets by open pipeline plus total lead count.",[rank("open_pipeline"),query("lead_count")])
    r=run(workspace(),"qwen3:4b",transport=Mock(side_effect=OSError("Offline")),cases=[case])
    assert r["outcomes"]=={"transport_error":1}


def test_report_keeps_rejected_model_proposal_and_reason():
    a=workspace()
    case=Case("S","Overall lead count and weighted pipeline in Qatar.",[query("lead_count"),query("weighted_pipeline","Qatar")])
    plan={"decision":"plan","operations":[{"kind":"query","metric":"lead_count","country":"Qatar"},{"kind":"query","metric":"weighted_pipeline","country":"Qatar"}]}
    # Both named scopes exist on the real fixture.
    r=run(a,"qwen3:4b",transport=Mock(return_value=plan),cases=[case])
    row=r["rows"][0]
    assert row["actual"] is None and row["model_proposal"]==plan
    assert row["diagnostic"]=="overall_scope" and row["outcome"]=="supported_declined"
    assert len(r["planner_schema_prompt_sha256"])==64

def test_benchmark_retains_both_attempts():
    a=workspace()
    case=Case("S","Lead count in Oman plus weighted pipeline in Qatar.",[query("lead_count","Oman"),query("weighted_pipeline","Qatar")])
    bad={"decision":"plan","operations":[]}
    good={"decision":"plan","operations":[{"kind":"query","metric":"lead_count","country":"Oman"},{"kind":"query","metric":"weighted_pipeline","country":"Qatar"}]}
    r=run(a,"qwen3:4b",transport=Mock(side_effect=[bad,good]),cases=[case])
    row=r["rows"][0]
    assert row["model_attempts"]==[bad,good] and row["model_calls"]==2
    assert row["initial_diagnostic"]=="query_contract" and row["outcome"]=="correct_plan"

def test_transfer_is_separate_and_frozen():
    from revenue_engine.assistant.tool_benchmark import TRANSFER_CASES, SUITES
    assert len(TRANSFER_CASES)==32
    assert sum(c.expected is not None for c in TRANSFER_CASES)==20
    assert len({c.id for c in TRANSFER_CASES})==32
    assert not {c.id for c in CASES}&{c.id for c in TRANSFER_CASES}
    assert not {c.question for c in CASES}&{c.question for c in TRANSFER_CASES}
    assert SUITES["development"] is CASES and SUITES["transfer"] is TRANSFER_CASES

def test_transfer_report_has_distinct_identity():
    case=Case("T","Lead count in Oman plus weighted pipeline in Qatar.",[query("lead_count","Oman"),query("weighted_pipeline","Qatar")])
    model=Mock(return_value={"decision":"plan","operations":[{"kind":"query","metric":"lead_count","country":"Oman"},{"kind":"query","metric":"weighted_pipeline","country":"Qatar"}]})
    r=run(workspace(),"qwen3:4b",transport=model,cases=[case],suite_name="tool-selection-transfer-v1")
    assert r["benchmark"]=="tool-selection-transfer-v1"
    assert len(r["case_set_sha256"])==64 and r["supported_correct"]==1
