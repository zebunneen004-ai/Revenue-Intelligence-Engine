import json
from datetime import date
import pytest
from revenue_engine.commercial_risk import assess
from revenue_engine.risk_workspace import render_workspace, workspace_payload


def fixture():
    rows=[dict(opportunity_id="a",account_id="x",owner_id="u",market="Qatar",status="open",
          amount_minor_units=12345,forecast_category="Commit",opportunity_type="New Customer",
          close_date=date(2026,12,3))]
    return assess({"as_of":"2026-12-02","currency":"USD"},
        {"open_pipeline_minor_units":12345,"status_counts":{"open":1}}, rows,
        {"a":{"probability":"50","next_step_present":False}})


def test_workspace_payload_and_filters():
    r=fixture()
    p=workspace_payload(r)
    assert p["queue"][0]["amount_minor_units"]=="12345"
    assert p["priority_breakdown"]["high"]["count"]==1
    html=render_workspace(r)
    assert "Affected open pipeline:" in html
    assert "Reset filters" in html
    assert "BigInt" in html
    assert "No exact-key candidates found" in html
    block=html.split('<script type="application/json" id="payload">',1)[1].split("</script>",1)[0]
    assert json.loads(block)==p


def test_workspace_escapes_and_rejects_inconsistent_rows():
    r=fixture()
    r["queue"][0]["market"]="</script><script>alert(1)</script>"
    assert "</script><script>alert(1)</script>" not in render_workspace(r)
    r["review_population"]["amount_minor_units"]+=1
    with pytest.raises(ValueError,match="reconcile"):
        render_workspace(r)
