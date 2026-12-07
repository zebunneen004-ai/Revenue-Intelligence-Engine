import pytest
from test_country_ranking import workspace
from test_grounded_query import fixture
from revenue_engine.sales_overview import build, render

def test_report_reconciles_and_retains_evidence():
    r=build(workspace())
    assert r["open"]["amount_minor_units"]==60000
    assert r["weighted"]["weighted_minor_units"]==30000
    assert r["markets"]["Oman"]["amount_minor_units"]==50000
    assert r["market_weighted"]["Oman"]["weighted_minor_units"]==25000
    assert r["leads"]["leads"]==10 and r["leads"]["converted_leads"]==5
    assert r["periods"]["current_month_remaining"]["count"]==1
    assert r["forecast"]["current_month_remaining"]["Commit"]["amount_minor_units"]==10000
    assert r["forecast"]["next_90_days"]["Best Case"]["count"]==0
    assert len(r["query_evidence"]["open"]["evidence"])==3
    assert len(r["query_evidence"]["leads"]["evidence"])==10
    md=render(r)
    assert "Synthetic portfolio demonstration" in md and "Meetings, proposals" in md
    assert "2026-12-07" in md and "2026-12-06" in md
    assert "no comparable earlier" in md

def test_missing_leads_and_probability_not_assumed_zero():
    a=fixture()
    a.advanced["a"]["probability"]=None
    r=build(a)
    assert r["leads"] is None and r["weighted"]["weighted_minor_units"] is None
    assert "no verified lead capture" in render(r)
    assert "Unavailable" in render(r)

def test_wrong_history_rejected():
    with pytest.raises(ValueError):
        build(workspace(),{"movement":{"current_date":"2026-12-01","currency":"USD","closing_pipeline_cents":60000}})

def test_mismatched_country_group_rejected():
    a=workspace()
    a.opportunities.allowed["market"]=["Qatar"]
    with pytest.raises(ValueError):
        build(a)


def test_independent_aggregate_audit_and_tamper():
    from revenue_engine.sales_overview_audit import audit
    a=workspace()
    report=build(a)
    rows=[{**r,"close_date":r["close_date"].isoformat()} for r in a.opportunities.rows]
    leads=[{**r,"is_converted":"true" if r["is_converted"] else "false","converted_opportunity_id":r["converted_opportunity_id"] or ""} for r in a.leads.rows]
    m={"as_of":a.day.isoformat(),"currency":a.currency}
    checks=audit(report,m,rows,a.opportunities.advanced,leads,a.leads.day.isoformat())
    assert "market_weighted Oman" in checks
    report["markets"]["Oman"]["amount_minor_units"]+=1
    with pytest.raises(ValueError,match="Mismatch"):
        audit(report,m,rows,a.opportunities.advanced,leads,a.leads.day.isoformat())
