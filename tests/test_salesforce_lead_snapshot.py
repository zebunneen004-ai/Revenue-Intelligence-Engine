from pathlib import Path
from unittest.mock import Mock
import pytest
from revenue_engine import salesforce_lead_snapshot as s

def records():
    result=[]
    for m,(country,converted,linked) in enumerate(zip(s.COUNTRIES,s.CONVERTED,s.LINKED)):
        for i in range(1,21):
            key=f"{m+1}-{i:02}"
            result.append({"Id":"lead-"+key,"Company":"SYN - LEAD - "+key,
                           "CreatedDate":"2026-12-01T00:00:00.000+0000",
                           "OwnerId":"owner","Country":country,"LeadSource":"Web",
                           "IsConverted":i<=converted,
                           "ConvertedOpportunityId":"opp-"+key if i<=linked else None})
    return result

def setup(monkeypatch,rows):
    mock=Mock(return_value=({"status":"READ_PREFLIGHT_PASS","api_version":"v65.0",
        "write_flags":{"createable":False,"updateable":False,"deletable":False}},rows))
    monkeypatch.setattr(s,"read_leads",mock)

def test_capture_roundtrip_and_tamper(monkeypatch,tmp_path):
    setup(monkeypatch,records())
    out,m,summary=s.capture("x","key","secret",root=tmp_path)
    assert m["metrics"]["lead_conversion_pct"]=="37.50"
    assert m["metrics"]["lead_to_opportunity_pct"]=="25.00"
    assert summary["breakdowns"]["country"]["Saudi Arabia"]["lead_conversion_pct"]=="60.00"
    rows,_,_=s.load_snapshot(out)
    assert len(rows)==120
    assert "secret" not in (out/"manifest.json").read_text()
    with (out/"leads.csv").open("a") as f:
        f.write("\n")
    with pytest.raises(ValueError):
        s.load_snapshot(out)

@pytest.mark.parametrize("kind",["missing","wrong_country","wrong_conversion","shared_link","duplicate"])
def test_reconciliation_rejects_bad_seed(monkeypatch,tmp_path,kind):
    r=records()
    if kind=="missing": r.pop()
    elif kind=="wrong_country": r[0]["Country"]="Oman"
    elif kind=="wrong_conversion": r[0]["IsConverted"]=False
    elif kind=="shared_link": r[1]["ConvertedOpportunityId"]=r[0]["ConvertedOpportunityId"]
    else: r[1]["Company"]=r[0]["Company"]
    setup(monkeypatch,r)
    with pytest.raises(ValueError):
        s.capture("x","key","secret",root=tmp_path)
    assert not list(tmp_path.iterdir())
