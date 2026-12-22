import pytest
from revenue_engine.leadership_brief import compare, demo, render

def test_demo_reconciles_fixed_month_and_movements():
    a,b=demo()
    r=compare(a,b,source="fictional_demo")
    m=r["movement"]
    assert m["opening_pipeline_cents"]==51000000
    assert m["closing_pipeline_cents"]==52000000
    assert m["net_change_cents"]==1000000
    assert r["target_month"]=="2026-12"
    c=r["commit_best_case"]
    assert c["opening_minor_units"]==36000000
    assert c["closing_minor_units"]==28000000
    assert c["delta_minor_units"]==-8000000
    assert sum(x["delta"] for x in c["evidence"])==c["delta_minor_units"]
    assert {x["opportunity_id"] for x in r["close_date_pushes"]}=={"HIST-DEMO-G"}
    assert r["close_date_pushes"][0]["crossed_month"]
    assert {x["status"]:x["current_amount_minor_units"] for x in r["observed_open_to_closed"]}=={"won":11000000,"lost":5500000}
    assert m["unresolved_missing_count"]==1
    assert "FICTIONAL HISTORICAL DEMONSTRATION" in render(r)
    assert "not booked or recognised revenue" in render(r)

def test_same_day_and_mismatched_scope_rejected():
    a,b=demo()
    with pytest.raises(ValueError,match="strictly later"):
        compare(a,a,source="fictional_demo")
    bad=(dict(b[0],scope="other"),b[1],b[2])
    with pytest.raises(ValueError,match="scope"):
        compare(a,bad,source="fictional_demo")
