import csv
from datetime import datetime, timezone
import hashlib
import json
import pytest
from revenue_engine.salesforce_activity_snapshot import normalize, analyze
from revenue_engine.sales_activity import FIELDS
from revenue_engine.salesforce_activity_audit import audit

@pytest.fixture
def folder(tmp_path):
    end = datetime(2026,12,15,12,tzinfo=timezone.utc)
    def event(i, label, owner, day):
        return {"Id":i,"Subject":"SYN - ACTIVITY - "+label,"OwnerId":owner,
                "StartDateTime":day+"T06:00:00Z","EndDateTime":day+"T07:00:00Z"}
    def task(i,label):
        return {"Id":i,"Subject":"SYN - ACTIVITY - "+label,"OwnerId":"B","Status":"Completed","IsClosed":True,"CompletedDateTime":"2026-12-15T08:00:00Z"}
    records={"Event":[event("e1","MEETING M1 HELD","A","2026-12-14"),event("e2","MEETING M2 DNS","A","2026-12-14"),
                       event("e3","MEETING M3 CANCELLED","B","2026-12-14"),event("e4","MEETING M4 HELD","B","2026-12-11")],
             "Task":[task("t1","PROPOSAL P1 LINK M1"),task("t2","PROPOSAL P2 LINK M1"),task("t3","TRIAL T1 LINK M4"),task("t4","PROPOSAL P3 LINK M4")]}
    rows,evidence=normalize(records,end)
    m={"schema_version":1,"source":"synthetic_salesforce_activity_snapshot","scope":"synthetic-explicit-subject-activity-v1",
       "write_flags":{obj:dict.fromkeys(("createable","updateable","deletable"),False) for obj in records},
       "capture_start_utc":end.isoformat(),"capture_end_utc":end.isoformat(),"reporting_date_gst":"2026-12-15",
       "record_counts":{k:len(v) for k,v in records.items()}}
    with (tmp_path/"activity_events.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
    (tmp_path/"source_evidence.json").write_text(json.dumps(evidence),encoding="utf-8")
    for file,key in [("activity_events.csv","csv_sha256"),("source_evidence.json","evidence_sha256")]:
        m[key]=hashlib.sha256((tmp_path/file).read_bytes()).hexdigest()
    (tmp_path/"manifest.json").write_text(json.dumps(m),encoding="utf-8")
    (tmp_path/"activity_report.json").write_text(json.dumps(analyze(rows,m)),encoding="utf-8")
    return tmp_path

def test_audit(folder):
    assert len(audit(folder))==30

@pytest.mark.parametrize("field",["held_meeting_to_proposal_pct","event_evidence_ids","linked_proposal_evidence_ids"])
def test_audit_detects_bad_report(folder,field):
    p=folder/"activity_report.json"
    r=json.loads(p.read_text())
    r["current_week_to_date"]["overall"][field]="incorrect"
    p.write_text(json.dumps(r))
    with pytest.raises(ValueError,match="overall metrics"):
        audit(folder)

def test_changed_source_hash(folder):
    p=folder/"source_evidence.json"
    p.write_text(p.read_text()+" ")
    with pytest.raises(ValueError,match="hash"):
        audit(folder)

def test_detects_csv_disagreement_even_with_updated_hash(folder):
    p=folder/"activity_events.csv"
    p.write_text(p.read_text().replace("cancelled","held"))
    mp=folder/"manifest.json"
    m=json.loads(mp.read_text());m["csv_sha256"]=hashlib.sha256(p.read_bytes()).hexdigest()
    mp.write_text(json.dumps(m))
    with pytest.raises(ValueError,match="normalized record identity"):
        audit(folder)
