import json
from datetime import date
import pytest
from revenue_engine.commercial_dashboard import dashboard_payload, render_dashboard


def test_payload_exact_and_open_only():
    m = {"as_of":"2026-12-02","currency":"USD","records":2}
    s = {"accounts":1,"open_pipeline_minor_units":10001,"status_counts":{"open":1,"won":1,"lost":0}}
    row = {"opportunity_id":"x","market":"Qatar","stage":"Qualification",
           "forecast_category":"Pipeline","opportunity_type":"(Not set)","owner_id":"u",
           "close_date":date(2027,1,1),"amount_minor_units":10001,"status":"open"}
    p = dashboard_payload(m,s,[row,dict(row,status="won")])
    assert len(p["open_rows"]) == 1
    assert p["open_rows"][0]["minor"] == "10001"
    assert p["open_rows"][0]["days"] == 30
    assert p["closed_counts"] == {"won":1,"lost":0}
    findings = {f["code"]:f for f in p["insights"]["findings"]}
    assert findings["missing_type"]["amount_minor_units"] == "10001"
    assert findings["near_term"]["opportunity_ids"] == ["x"]
    assert findings["near_term"]["open_deals"] == 1
    assert all(set(f["opportunity_ids"]) <= {"x"} for f in findings.values())
    assert p["insights"]["open_pipeline_minor_units"] == "10001"
    assert "Full snapshot" in render_dashboard(p)
    with pytest.raises(ValueError, match="reconcile"):
        dashboard_payload(m,dict(s,open_pipeline_minor_units=10002),[row])


def test_json_is_inert_and_round_trips():
    payload = {"label":"</script><script>alert(1)</script>&"}
    html = render_dashboard(payload)
    assert payload["label"] not in html
    block = html.split('<script type="application/json" id="payload">',1)[1].split("</script>",1)[0]
    assert json.loads(block) == payload
    assert "default-src 'none'" in html
    assert "__PAYLOAD__" not in html
