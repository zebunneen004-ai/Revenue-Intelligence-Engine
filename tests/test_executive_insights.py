from datetime import date
import pytest
from revenue_engine.executive_insights import generate, render


def row(i, value, days, **kwargs):
    from datetime import timedelta
    return dict(opportunity_id=i, status="open", amount_minor_units=value,
                close_date=date(2026,12,2)+timedelta(days=days), market="Qatar",
                owner_id="u", forecast_category="Pipeline", opportunity_type="(Not set)") | kwargs


def test_findings_evidence_and_date_boundaries():
    rows = [row("a",10001,-1),row("b",20000,0),row("c",30000,60),
            row("d",40000,61,opportunity_type="New Customer"),
            row("e",50000,0,status="won")]
    m = {"as_of":"2026-12-02","currency":"USD"}
    s = {"status_counts":{"open":4},"open_pipeline_minor_units":100001}
    result = generate(m,s,rows)
    f = {x["code"]:x for x in result["findings"]}
    assert f["missing_type"]["opportunity_ids"] == ["a","b","c"]
    assert f["missing_type"]["amount_minor_units"] == 60001
    assert f["overdue"]["opportunity_ids"] == ["a"]
    assert f["near_term"]["opportunity_ids"] == ["b","c"]
    assert f["near_term"]["amount_minor_units"] == 50000
    assert f["single_owner"]["open_deals"] == 4
    assert "not forecast revenue" in render(result)
    assert "may overlap" in render(result)
    assert "Week-on-week changes require" in render(result)


def test_empty_and_invalid():
    m = {"as_of":"2026-12-02","currency":"USD"}
    s = {"status_counts":{"open":0},"open_pipeline_minor_units":0}
    assert generate(m,s,[])["findings"] == []
    with pytest.raises(ValueError,match="reconcile"):
        generate(m,s,[row("a",100,0)])
