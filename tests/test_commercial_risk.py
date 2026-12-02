from datetime import date
from revenue_engine.commercial_risk import assess, render

def test_unique_queue_and_duplicate_hypothesis():
    def row(i, amount, close, category="Pipeline", typ="New Customer", account="a", status="open"):
        return dict(opportunity_id=i,amount_minor_units=amount,close_date=date.fromisoformat(close),
            forecast_category=category,opportunity_type=typ,account_id=account,owner_id="u",market="Qatar",status=status)
    rows=[row("a",10000,"2026-12-01","Commit","(Not set)"),
          row("b",10000,"2026-12-01"),row("c",10000,"2026-12-01"),
          row("d",20000,"2026-12-20"),row("e",30000,"2027-03-01"),
          row("f",40000,"2027-03-01"),row("g",10000,"2026-12-01",status="won")]
    advanced={r["opportunity_id"]:{"probability":"50","next_step_present":r["opportunity_id"] in ("b","c","f","g")} for r in rows}
    m={"as_of":"2026-12-02","currency":"USD"}
    s={"open_pipeline_minor_units":120000,"status_counts":{"open":6}}
    r=assess(m,s,rows,advanced)
    assert r["review_population"]["count"]==5
    assert r["review_population"]["amount_minor_units"]==80000
    assert r["priority_breakdown"]["high"]["count"]==3
    assert r["priority_breakdown"]["medium"]["opportunity_ids"]==["d"]
    assert r["priority_breakdown"]["routine"]["opportunity_ids"]==["e"]
    assert r["duplicate_screen"]["candidate_group_count"]==1
    assert r["duplicate_screen"]["hypothetical_reduction_minor_units"]==20000
    assert r["duplicate_screen"]["hypothetical_pipeline_if_all_groups_confirmed_and_one_retained"]==100000
    assert r["duplicate_screen"]["reported_pipeline_minor_units"]==120000
    assert "not evidence of inactivity" in render(r)

def test_no_flags():
    r=assess({"as_of":"2026-12-02","currency":"USD"},{"open_pipeline_minor_units":0,"status_counts":{"open":0}},[],{})
    assert r["queue"]==[]
    assert r["duplicate_screen"]["candidate_group_count"]==0
