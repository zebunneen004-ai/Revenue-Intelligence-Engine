from revenue_engine.leadership_brief import compare, demo
from revenue_engine.leadership_workspace import render_workspace


def test_workspace_has_evidence_and_clear_demo_label():
    r=compare(*demo(),source="fictional_demo")
    page=render_workspace(r)
    for expected in ("FICTIONAL HISTORICAL DEMONSTRATION","USD 520,000.00","USD 280,000.00","HIST-DEMO-G","Leadership email draft","default-src 'none'"):
        assert expected in page
    assert "Nothing is sent automatically" in page


def test_record_text_is_escaped():
    r=compare(*demo(),source="fictional_demo")
    r["movement"]["evidence"][0]["opportunity_id"]="<script>alert(1)</script>"
    page=render_workspace(r)
    assert "<script>" not in page
    assert "&lt;script&gt;" in page


def test_narrative_and_signed_changes():
    r=compare(*demo(),source="fictional_demo")
    page=render_workspace(r)
    assert "1 opportunity remains" in page
    assert "1 deal · current amounts" in page
    assert "−22.2%" in page
    assert "USD 90,000.00 from category changes out of scope" in page
    assert "USD 50,000.00 from closing-month changes out of scope" in page
    assert "USD 150,000.00 from newly observed open deals" in page
    assert "absolute change" not in page
