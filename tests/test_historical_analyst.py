from types import SimpleNamespace
from unittest.mock import Mock
from revenue_engine.historical_analyst import QUESTION, history_answer
from revenue_engine.leadership_brief import compare, demo
from revenue_engine.assistant.analyst_workspace import dispatch

def test_history_exact_endpoint_and_evidence():
    a,b=demo()
    history=compare(a,b,source="fictional_demo")
    analyst=SimpleNamespace()
    router=Mock()
    r=dispatch(analyst,{"question":QUESTION},router,history=history)
    router.assert_not_called()
    assert r["status"]=="ok" and r["source"]=="fictional_demo"
    assert r["history"]["days"]==7
    assert r["history"]["opening"]=="USD 510,000.00"
    assert r["history"]["closing"]=="USD 520,000.00"
    assert r["history"]["net"]=="USD 10,000.00"
    assert r["history"]["gross"]=="USD 200,000.00"
    assert len(r["evidence"])==7
    assert "does not establish newly created pipeline" in r["answer"]
    assert "FICTIONAL HISTORICAL DEMONSTRATION" in r["history"]["brief"]

def test_history_missing_does_not_call_model():
    analyst=SimpleNamespace(unavailable=lambda message: {"status":"unavailable","answer":message})
    router=Mock()
    r=dispatch(analyst,{"question":QUESTION},router)
    router.assert_not_called()
    assert r["status"]=="unavailable"
    assert "two comparable" in r["answer"]
