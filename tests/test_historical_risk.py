from datetime import date
from types import SimpleNamespace
from revenue_engine.historical_risk import compare_high_priority

def endpoint(day, rows, flags):
    return SimpleNamespace(day=date.fromisoformat(day),currency="USD",
        rows=[{"opportunity_id":oid,"amount_minor_units":amount,"close_date":date.fromisoformat(close)}
              for oid,amount,close in rows],
        review={oid:{"priority":priority,"flags":reasons} for oid,priority,reasons in flags})

def test_date_driven_review_movement_with_unchanged_amount():
    rows=[("a",10000,"2026-12-04"),("b",20000,"2026-12-01")]
    a=endpoint("2026-12-02",rows,[("b","high",["past_due"])])
    b=endpoint("2026-12-07",rows,[("a","high",["past_due"]),("b","high",["past_due"])])
    r=compare_high_priority(a,b)
    assert (r["previous_count"],r["current_count"],r["entered"],r["left"])==(1,2,1,0)
    assert r["delta_minor_units"]==10000
    assert len(r["evidence"])==1
    assert r["evidence"][0]["previous_flags"]==[] and r["evidence"][0]["current_flags"]==["past_due"]

def test_review_exit_and_retained_amount_change():
    a=endpoint("2026-12-02",[("a",10000,"2026-12-01"),("b",20000,"2026-12-01")],
               [("a","high",["past_due"]),("b","high",["past_due"])])
    b=endpoint("2026-12-07",[("b",25000,"2026-12-01")],[("b","high",["past_due"])])
    r=compare_high_priority(a,b)
    assert r["left"]==1 and r["entered"]==0 and r["delta_minor_units"]==-5000
    assert [row["transition"] for row in r["evidence"]]==["left","retained_changed"]
    assert r["evidence"][0]["current_priority"]=="not_open_or_not_visible"
