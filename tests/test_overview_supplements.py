import pytest
from test_country_ranking import workspace
from test_salesforce_activity_audit import folder as activity_folder  # noqa: F401  (a fixture)
from test_salesforce_creation_audit import folder as creation_folder  # noqa: F401  (a fixture)
from revenue_engine.sales_overview import build,render
from revenue_engine.overview_supplements import attach
from revenue_engine.sales_overview_audit import audit_supplements

def test_activity_attachment(activity_folder):
    base=build(workspace())
    r=attach(base,activity=activity_folder,confirmed=True)
    assert r["schema_version"]==2 and base["schema_version"]==1
    assert r["supplements"]["activity"]["independent_checks"]==30
    assert "Meetings, proposals, attendance and activity conversion" not in r["unavailable_metrics"]
    md=render(r)
    assert "2026-12-07" in md and "2026-12-15" in md
    assert "not an atomic snapshot" in md and "Salesforce activity intelligence" in md
    assert len(audit_supplements(r,activity=activity_folder))==2
    r["supplements"]["activity"]["report"]["as_of"]="2026-12-14"
    with pytest.raises(ValueError,match="source packet"):
        audit_supplements(r,activity=activity_folder)

def test_creation_attachment(creation_folder):
    base=build(workspace())
    r=attach(base,creation=creation_folder,confirmed=True)
    assert r["supplements"]["creation"]["independent_checks"]==26
    assert "Original creation-time amounts" in render(r)
    assert "Amounts are current at capture" in render(r)
    assert len(audit_supplements(r,creation=creation_folder))==3
    with pytest.raises(ValueError,match="membership"):
        audit_supplements(r)
    base["currency"]="AED"
    with pytest.raises(ValueError,match="currency"):
        attach(base,creation=creation_folder,confirmed=True)

def test_confirmation_required(activity_folder):
    with pytest.raises(ValueError,match="Confirm captures"):
        attach(build(workspace()),activity=activity_folder)

def test_legacy_report_unchanged():
    base=build(workspace())
    assert attach(base) is base
    assert audit_supplements(base)==[]

def test_bad_source_blocks_attachment(creation_folder):
    p=creation_folder/"creation_report.json"
    import json
    r=json.loads(p.read_text())
    r["all_visible"]["created_count"]+=1
    p.write_text(json.dumps(r))
    with pytest.raises(ValueError,match="all visible totals"):
        attach(build(workspace()),creation=creation_folder,confirmed=True)
