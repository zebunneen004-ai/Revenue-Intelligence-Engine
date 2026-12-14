from datetime import datetime,timezone
from urllib.parse import parse_qs,urlsplit
import pytest
from revenue_engine.salesforce_activity_snapshot import normalize,analyze,capture,REQUIRED,PREFIX
from revenue_engine.salesforce_readonly import SalesforceError

FINISHED=datetime(2026,12,15,12,tzinfo=timezone.utc)
ORIGIN="https://example-dev-ed.develop.my.salesforce.com"

def fixture():
    def e(i,subject,start,end):
        return {"Id":i,"Subject":PREFIX+subject,"OwnerId":"A","StartDateTime":start,"EndDateTime":end}
    def t(i,subject):
        return {"Id":i,"Subject":PREFIX+subject,"OwnerId":"B","Status":"Completed","IsClosed":True,
                "CompletedDateTime":"2026-12-15T08:00:00Z"}
    return {"Event":[e("e1","MEETING M1 HELD","2026-12-14T06:00:00Z","2026-12-14T07:00:00Z"),
                    e("e2","MEETING M2 DNS","2026-12-14T08:00:00Z","2026-12-14T09:00:00Z"),
                    e("e3","MEETING M3 HELD","2026-12-11T06:00:00Z","2026-12-11T07:00:00Z")],
            "Task":[t("t1","PROPOSAL P1 LINK M1"),t("t2","PROPOSAL P2 LINK M1"),
                    t("t3","PROPOSAL P3 LINK M3"),t("t4","TRIAL T1 UNLINKED")]}

def test_normalize_and_aggregate():
    rows,evidence=normalize(fixture(),FINISHED)
    assert len(rows)==len(evidence)==7
    assert {r["meeting_id"] for r in rows if r["kind"]=="proposal"}=={"e1","e3"}
    r=analyze(rows,{"source":"synthetic_salesforce_activity_snapshot","reporting_date_gst":"2026-12-15",
                    "record_counts":{"Event":3,"Task":4}})
    p=r["current_week_to_date"]
    assert p["overall"]["held_meetings"]==1
    assert p["overall"]["did_not_show_pct"]=="50.00"
    assert p["overall"]["proposals_sent"]==3
    assert p["overall"]["held_meetings_with_linked_proposal"]==1
    assert p["by_owner"]["A"]["held_meeting_to_proposal_pct"]=="100.00"
    assert p["by_owner"]["B"]["held_meeting_to_proposal_pct"] is None
    assert r["last_complete_week"]["overall"]["held_meetings_with_linked_proposal"]==1
    assert r["last_complete_week"]["overall"]["proposals_sent"]==0

@pytest.mark.parametrize("case",["unknown","duplicate","bad_link","open_task","future","early","wrong_scope","bad_interval"])
def test_invalid(case):
    r=fixture()
    if case=="unknown": r["Event"][0]["Subject"]=PREFIX+"MEETING M1 UNKNOWN"
    elif case=="duplicate": r["Task"][1]["Subject"]=r["Task"][0]["Subject"]
    elif case=="bad_link": r["Task"][0]["Subject"]=PREFIX+"PROPOSAL P1 LINK M2"
    elif case=="open_task": r["Task"][0]["IsClosed"]=False
    elif case=="future": r["Task"][0]["CompletedDateTime"]="2026-12-16T00:00:00Z"
    elif case=="early": r["Task"][0]["CompletedDateTime"]="2026-12-14T06:30:00Z"
    elif case=="wrong_scope": r["Event"][0]["Subject"]="Meeting"
    else: r["Event"][0]["EndDateTime"]=r["Event"][0]["StartDateTime"]
    with pytest.raises(ValueError):
        normalize(r,FINISHED)

def test_write_permissions_block_before_any_queries():
    calls=[]
    def transport(url,**kw):
        calls.append(url)
        if url.endswith("/token"): return {"access_token":"dummy","instance_url":ORIGIN}
        obj=url.split("/")[-2]
        return {"createable":obj=="Task","updateable":False,"deletable":False,"queryable":True,
                "fields":[{"name":k} for k in REQUIRED[obj]]}
    with pytest.raises(SalesforceError):
        capture(ORIGIN,"key","secret",transport=transport)
    assert len(calls)==3 and not any("/query?" in x for x in calls)

def test_empty_capture_scope():
    calls=[]
    def transport(url,**kw):
        calls.append(url)
        if url.endswith("/token"): return {"access_token":"dummy","instance_url":ORIGIN}
        assert kw=={"token":"dummy"}
        if url.endswith("/describe"):
            return {"createable":False,"updateable":False,"deletable":False,"queryable":True,
                    "fields":[{"name":k} for k in REQUIRED[url.split("/")[-2]]]}
        assert "WHERE Subject LIKE 'SYN - ACTIVITY - %'" in parse_qs(urlsplit(url).query)["q"][0]
        return {"done":True,"totalSize":0,"records":[]}
    with pytest.raises(ValueError,match="No visible"):
        capture(ORIGIN,"key","secret",transport=transport)
    assert len(calls)==5
