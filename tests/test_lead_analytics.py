from datetime import datetime,date
from pathlib import Path
import pytest

from revenue_engine.lead_analytics import load_leads,analyze

CAPTURE=datetime.fromisoformat("2026-12-03T12:00:00+04:00")
FIXTURE=Path(__file__).resolve().parents[1]/"examples/v2/leads.csv"


def test_fictional_counts_and_link_grain():
    rows,digest=load_leads(FIXTURE,CAPTURE)
    r=analyze(rows,CAPTURE)
    m=r["metrics"]
    assert m=={"leads":10,"converted_leads":5,"unconverted_leads":5,
               "leads_linked_to_opportunity":4,"converted_without_opportunity":1,
               "distinct_linked_opportunity_ids":3,"lead_conversion_pct":"50.00",
               "lead_to_opportunity_pct":"40.00"}
    assert len(digest)==64
    assert r["breakdowns"]["country"]["Saudi Arabia"]["leads"]==3
    assert r["breakdowns"]["country"]["(Not set)"]["leads"]==1


def test_cohort_and_timezone_boundary():
    rows,_=load_leads(FIXTURE,CAPTURE)
    r=analyze(rows,CAPTURE,start=date(2026,11,1),end=date(2026,11,30))
    assert r["metrics"]["leads"]==7
    assert r["metrics"]["converted_leads"]==4
    assert r["metrics"]["lead_conversion_pct"]=="57.14"
    assert "SYN-L08" not in {x["lead_id"] for x in r["evidence"]}
    r=analyze(rows,CAPTURE,country="Bahrain")
    assert r["metrics"]["lead_conversion_pct"] is None
    with pytest.raises(ValueError):
        analyze(rows,CAPTURE,end=date(2027,1,1))


@pytest.mark.parametrize("bad",[
    "SYN-L01,2026-11-02T09:00:00+04:00,false,,Qatar,Web,SYN-U01",
    "X,2026-11-02T09:00:00+04:00,false,SYN-O1,Qatar,Web,SYN-U01",
    "X,2026-11-02T09:00:00+04:00,unknown,,Qatar,Web,SYN-U01",
    "X,2026-11-02T09:00:00,false,,Qatar,Web,SYN-U01",
    "X,2027-01-01T09:00:00+04:00,false,,Qatar,Web,SYN-U01",
])
def test_invalid_input_fails_closed(tmp_path,bad):
    path=tmp_path/"leads.csv"
    path.write_text(FIXTURE.read_text()+bad+"\n")
    with pytest.raises(ValueError):
        load_leads(path,CAPTURE)
