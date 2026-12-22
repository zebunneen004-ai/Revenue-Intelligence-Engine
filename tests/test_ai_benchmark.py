from types import SimpleNamespace
from revenue_engine.assistant.benchmark_cases import cases, select_cases, Case
from revenue_engine.assistant.ai_benchmark import evaluate, summarize, evidence_consistent
from revenue_engine.grounded_query import QUESTIONS
from revenue_engine.assistant.llm_router import FIELDS, validate_plan


def test_suite_contract():
    all_cases=cases()
    assert len(all_cases)==200
    assert len({c.id for c in all_cases})==200
    assert len({c.question for c in all_cases})==200
    assert len(select_cases("smoke"))==12
    for c in all_cases:
        key=" ".join(c.question.strip().casefold().rstrip("?").split())
        if c.group=="exact":
            assert QUESTIONS[key]==c.expected
        else:
            assert key not in QUESTIONS
        if c.expected is not None:
            assert validate_plan({"decision":"query",**dict.fromkeys(FIELDS),**c.expected})==c.expected


def test_unavailable_is_not_execution_error():
    case=Case("u","injection","fictional test",None)
    def result(interpreter):
        return {"status":"unavailable","query":None,"evidence":[],"interpreter":interpreter}
    good=SimpleNamespace(ask=lambda *_:result("Local AI; validated local calculation"))
    bad=SimpleNamespace(ask=lambda *_:result("Local AI unavailable; no external fallback"))
    rows=[evaluate(case,None,good),evaluate(case,None,bad)]
    assert [r["outcome"] for r in rows]==["pass","execution_error"]
    assert summarize(rows)["groups"]["unsupported_end_to_end"]["pass_rate"]==0.5


def test_scope_and_evidence():
    q={"metric":"open_pipeline","market":"Qatar"}
    case=Case("s","supported","fictional test",q)
    result={"status":"ok","query":q,"metrics":{"count":1,"amount_minor_units":123},
            "evidence":[{"opportunity_id":"x","amount_minor_units":123}],
            "answer":"USD 1.23"}
    a=SimpleNamespace(query=lambda _:result)
    router=lambda r:SimpleNamespace(ask=lambda *_:r)
    assert evaluate(case,a,router(result))["outcome"]=="pass"
    assert evaluate(case,a,router({**result,"query":{"metric":"open_pipeline"}}))["outcome"]=="wrong_scope"
    assert evaluate(case,a,router({**result,"evidence":[{"opportunity_id":"x","amount_minor_units":999}]}))["outcome"]=="grounding_failure"
    assert evidence_consistent(result) is True


def test_challenge_suite_is_distinct_and_schema_valid():
    challenge=select_cases("challenge")
    assert len(challenge)==32
    assert len({c.id for c in challenge})==32
    assert len({c.question for c in challenge})==32
    assert not ({c.question.casefold() for c in challenge} & {c.question.casefold() for c in cases()})
    assert sum(c.expected is not None for c in challenge)==16
    for c in challenge:
        key=" ".join(c.question.strip().casefold().rstrip("?").split())
        assert key not in QUESTIONS
        if c.expected is not None:
            assert validate_plan({"decision":"query",**dict.fromkeys(FIELDS),**c.expected})==c.expected
