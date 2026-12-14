from datetime import date
import pytest
from revenue_engine.sales_activity import analyze, demo, render

def run(rows=None):
    data,start,as_of=demo()
    return analyze(data if rows is None else rows,start,as_of,source="fictional_demo")

def test_weekly_events_and_cohort_are_distinct():
    r=run()
    m=r["current"]["overall"]
    assert (m["held_meetings"],m["did_not_show"],m["cancelled_meetings"],m["proposals_sent"],m["trials_started"])==(5,1,1,5,1)
    assert m["did_not_show_pct"]=="16.67"
    assert m["held_meetings_with_linked_proposal"]==3
    assert m["held_meeting_to_proposal_pct"]=="60.00"
    assert "FOLLOW-P1" in m["linked_proposal_evidence_ids"]
    assert "FOLLOW-P1" not in m["event_evidence_ids"]
    assert r["previous"]["overall"]["held_meetings_with_linked_proposal"]==2
    assert r["delta"]["proposals_sent"]==4
    assert "synthetic demonstration" in render(r)

def test_owner_attribution():
    owners=run()["current"]["by_owner"]
    assert owners["DEMO-REP-A"]["held_meeting_to_proposal_pct"]=="50.00"
    assert owners["DEMO-REP-B"]["proposals_sent"]==2
    assert owners["DEMO-REP-B"]["held_meetings_with_linked_proposal"]==1
    assert owners["DEMO-REP-C"]["held_meeting_to_proposal_pct"]=="100.00"

def test_empty_denominator():
    r=run([])
    assert r["current"]["overall"]["did_not_show_pct"] is None
    assert r["current"]["overall"]["held_meeting_to_proposal_pct"] is None

@pytest.mark.parametrize("mutation",["duplicate","future","unknown_link","before_meeting","no_show_link","invalid_outcome"])
def test_invalid_records(mutation):
    rows,_,_=demo()
    if mutation=="duplicate": rows.append(dict(rows[0]))
    elif mutation=="future": rows[0]["occurred_on"]="2026-12-15"
    elif mutation=="unknown_link": rows[-1]["meeting_id"]="missing"
    elif mutation=="before_meeting": rows[-1]["occurred_on"]="2026-12-01"
    elif mutation=="no_show_link": rows[-1]["meeting_id"]="NEW-N1"
    else: rows[0]["outcome"]="unknown"
    with pytest.raises(ValueError):
        run(rows)

def test_partial_week_rejected():
    rows,start,_=demo()
    with pytest.raises(ValueError):
        analyze(rows,start,date(2026,12,10),source="fictional_demo")
