import csv
import hashlib
import json
import pytest
from revenue_engine.salesforce_creation_cohorts import analyze,FIELDS
from revenue_engine.salesforce_creation_audit import audit

@pytest.fixture
def folder(tmp_path):
    rows = [
        dict(zip(FIELDS,("a","2026-12-06","A","New","won",20000))),
        dict(zip(FIELDS,("b","2026-12-07","A","New","open",10000))),
        dict(zip(FIELDS,("c","2026-12-13","B","Renewal","lost",5000))),
        dict(zip(FIELDS,("d","2026-12-14","B","New","open",30000))),
        dict(zip(FIELDS,("e","2026-11-01","A","New","open",0))),
    ]
    p = tmp_path/"creation_cohort.csv"
    with p.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
    m={"schema_version":1,"source":"synthetic_salesforce_creation_snapshot","scope":"synthetic-opportunity-creation-cohorts-v1",
       "write_flags":dict.fromkeys(("createable","updateable","deletable"),False),
       "currency":"USD","currency_source":"operator_confirmed_single_currency",
       "capture_start_utc":"2026-12-15T08:00:00+00:00","capture_end_utc":"2026-12-15T08:01:00+00:00",
       "reporting_date_gst":"2026-12-15","records":len(rows),"csv_sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
    (tmp_path/"manifest.json").write_text(json.dumps(m),encoding="utf-8")
    (tmp_path/"creation_report.json").write_text(json.dumps(analyze(rows,m)),encoding="utf-8")
    return tmp_path

def test_pass(folder):
    assert len(audit(folder)) == 26

@pytest.mark.parametrize("key",["metrics","by_owner","by_type","evidence_ids","start"])
def test_bad_report(folder,key):
    p=folder/"creation_report.json"
    r=json.loads(p.read_text());r["last_complete_week"][key]=None
    p.write_text(json.dumps(r))
    with pytest.raises(ValueError,match="Mismatch"):
        audit(folder)

def test_hash(folder):
    p=folder/"creation_cohort.csv";p.write_bytes(p.read_bytes()+b"\n")
    with pytest.raises(ValueError,match="hash"):
        audit(folder)

def test_future_date_with_updated_hash(folder):
    p=folder/"creation_cohort.csv"
    p.write_bytes(p.read_bytes().replace(b"2026-12-14",b"2026-12-16"))
    mp=folder/"manifest.json";m=json.loads(mp.read_text())
    m["csv_sha256"]=hashlib.sha256(p.read_bytes()).hexdigest()
    mp.write_text(json.dumps(m))
    with pytest.raises(ValueError,match="Invalid normalized record"):
        audit(folder)
