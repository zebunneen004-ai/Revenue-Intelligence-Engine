"""Read-only Task/Event capture for an isolated, explicitly labelled synthetic activity experiment."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
from getpass import getpass
import hashlib
import json
from pathlib import Path
import re
import tempfile

from .sales_activity import FIELDS, METRICS, aggregate, validate
from .salesforce_readonly import SalesforceError, request_json, validate_origin
from .salesforce_snapshot import VERSION, GST, query_all

PREFIX="SYN - ACTIVITY - "
KEY=r"[A-Z][A-Z0-9]{0,15}"
MEETING=re.compile(r"MEETING ("+KEY+r") (HELD|DNS|CANCELLED)")
TASK=re.compile(r"(PROPOSAL|TRIAL) ("+KEY+r") (?:LINK ("+KEY+r")|UNLINKED)")
REQUIRED={
    "Event":("Id","Subject","OwnerId","StartDateTime","EndDateTime"),
    "Task":("Id","Subject","OwnerId","Status","IsClosed","CompletedDateTime"),
}
FLAGS=("createable","updateable","deletable")
SCOPE="synthetic-explicit-subject-activity-v1"

def timestamp(value,finished):
    if not isinstance(value,str):
        raise ValueError("Missing activity timestamp")
    dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.tzinfo is None or dt.utcoffset() is None or dt>finished:
        raise ValueError("Invalid or future activity timestamp")
    return dt

def normalize(records,finished):
    rows=[]; evidence=[]; keys={}; ids=set(); pending=[]
    def base(r,obj):
        if not isinstance(r,dict) or not set(REQUIRED[obj])<=r.keys():
            raise ValueError("Incomplete activity record")
        oid,owner,subject=r["Id"],r["OwnerId"],r["Subject"]
        if any(not isinstance(v,str) or not v.strip() or v!=v.strip() for v in (oid,owner,subject)) or oid in ids:
            raise ValueError("Invalid or duplicate activity identity")
        if not subject.startswith(PREFIX):
            raise ValueError("Record outside synthetic activity scope")
        ids.add(oid)
        return oid,owner,subject[len(PREFIX):]
    for r in records["Event"]:
        oid,owner,label=base(r,"Event")
        m=MEETING.fullmatch(label)
        if not m:
            raise ValueError("Unrecognised synthetic Event subject")
        key,outcome=m.groups()
        if key in keys:
            raise ValueError("Duplicate synthetic activity key")
        start=timestamp(r["StartDateTime"],finished)
        end=timestamp(r["EndDateTime"],finished)
        if end<=start:
            raise ValueError("Invalid Event interval")
        state={"HELD":"held","DNS":"did_not_show","CANCELLED":"cancelled"}[outcome]
        keys[key]=(oid,state,end)
        rows.append(dict(zip(FIELDS,(oid,owner,"meeting",start.astimezone(GST).date().isoformat(),state,""))))
        evidence.append({"object":"Event","record_id":oid,"subject":r["Subject"],"start_utc":start.astimezone(timezone.utc).isoformat(),
                         "end_utc":end.astimezone(timezone.utc).isoformat(),"owner_id":owner})
    for r in records["Task"]:
        oid,owner,label=base(r,"Task")
        m=TASK.fullmatch(label)
        if not m:
            raise ValueError("Unrecognised synthetic Task subject")
        kind,key,link=m.groups()
        if key in keys:
            raise ValueError("Duplicate synthetic activity key")
        if r["IsClosed"] is not True or r["Status"]!="Completed":
            raise ValueError("Synthetic Task must be explicitly Completed")
        end=timestamp(r["CompletedDateTime"],finished)
        keys[key]=(oid,kind,end)
        pending.append((oid,owner,kind,link,end,r))
    for oid,owner,kind,link,end,r in pending:
        meeting_id=""
        if link:
            match=keys.get(link)
            if not match or match[1]!="held" or match[2]>end:
                raise ValueError("Missing held meeting link or invalid completion chronology")
            meeting_id=match[0]
        rows.append(dict(zip(FIELDS,(oid,owner,kind.lower(),end.astimezone(GST).date().isoformat(),
                                     "sent" if kind=="PROPOSAL" else "started",meeting_id))))
        evidence.append({"object":"Task","record_id":oid,"subject":r["Subject"],"status":r["Status"],
                         "completed_utc":end.astimezone(timezone.utc).isoformat(),"owner_id":owner})
    validate(rows,finished.astimezone(GST).date())
    return sorted(rows,key=lambda r:r["activity_id"]),sorted(evidence,key=lambda r:r["record_id"])

def capture(origin,key,secret,*,transport=request_json):
    origin=validate_origin(origin)
    if not key.strip() or not secret.strip():
        raise ValueError("Credentials required")
    started=datetime.now(timezone.utc)
    auth=transport(origin+"/services/oauth2/token",form={"grant_type":"client_credentials","client_id":key,"client_secret":secret})
    if (not isinstance(auth,dict) or not isinstance(auth.get("access_token"),str) or not auth["access_token"]
            or auth.get("instance_url")!=origin):
        raise SalesforceError("Invalid authentication or unexpected instance URL")
    token=auth["access_token"]
    flags={}
    for obj,fields in REQUIRED.items():
        meta=transport(origin+f"/services/data/{VERSION}/sobjects/{obj}/describe",token=token)
        flags[obj]={k:meta.get(k) for k in FLAGS}
        names={f.get("name") for f in meta.get("fields",[]) if isinstance(f,dict)}
        if any(v is not False for v in flags[obj].values()) or meta.get("queryable") is not True or not set(fields)<=names:
            raise SalesforceError(obj+": read-only permissions or required fields unverified")
    records={obj:query_all(origin,token,"SELECT "+", ".join(fields)+" FROM "+obj+
                  " WHERE Subject LIKE 'SYN - ACTIVITY - %' ORDER BY Id",transport=transport)
             for obj,fields in REQUIRED.items()}
    finished=datetime.now(timezone.utc)
    if started.astimezone(GST).date()!=finished.astimezone(GST).date():
        raise ValueError("Capture crossed reporting midnight")
    if not any(records.values()):
        raise ValueError("No visible synthetic activity records; no report created")
    rows,evidence=normalize(records,finished)
    manifest={"schema_version":1,"source":"synthetic_salesforce_activity_snapshot","scope":SCOPE,
              "api_version":VERSION,"write_flags":flags,"capture_start_utc":started.isoformat(),
              "capture_end_utc":finished.isoformat(),"reporting_date_gst":finished.astimezone(GST).date().isoformat(),
              "record_counts":{obj:len(rs) for obj,rs in records.items()}}
    return rows,evidence,manifest

def analyze(rows,manifest):
    from datetime import date
    day=date.fromisoformat(manifest["reporting_date_gst"])
    events=validate(rows,day)
    if len(events)!=sum(manifest["record_counts"].values()):
        raise ValueError("Capture count mismatch")
    monday=day-timedelta(days=day.weekday())
    owners=sorted({r["owner_id"] for r in events.values()})
    def period(start,end):
        chosen=[r for r in events.values() if (start is None or start.isoformat()<=r["occurred_on"]) and r["occurred_on"]<=end.isoformat()]
        total=aggregate(events,chosen,day)
        groups={o:aggregate(events,[r for r in chosen if r["owner_id"]==o],day) for o in owners}
        for k in (*METRICS,"held_meetings_with_linked_proposal"):
            if sum(g[k] for g in groups.values())!=total[k]:
                raise ValueError("Owner totals do not reconcile")
        return {"start":start.isoformat() if start else None,"end":end.isoformat(),"overall":total,"by_owner":groups}
    return {"source":manifest["source"],"as_of":day.isoformat(),
            "all_visible":period(None,day),
            "previous_complete_week":period(monday-timedelta(days=14),monday-timedelta(days=8)),
            "last_complete_week":period(monday-timedelta(days=7),monday-timedelta(days=1)),
            "current_week_to_date":period(monday,day),"owners":owners,
            "limitations":["Personal synthetic Developer Edition only; outcomes and relationship keys are explicitly encoded in test subjects, not native attendance or production CRM mappings.",
                           "Event date is GST start date; Task date is GST CompletedDateTime. Task must be Completed and closed.",
                           "Meeting conversion counts distinct held meetings with linked completed proposal tasks through capture date; attributed to meeting owner.",
                           "No-show rate excludes cancelled meetings. Zero denominators are unavailable.",
                           "Weeks use Monday–Sunday GST; current week to date is partial. Cohorts have unequal follow-up.",
                           "All matching visible records only; coverage not independently established. No CRM writes."]}

def render(r):
    lines=["# Salesforce activity intelligence — synthetic experiment","",f"Captured through {r['as_of']} (GST).","",
           "| Scope | Held | DNS | Cancelled | Proposals | Trials | No-show rate | Linked meeting conversion |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    def rate(v): return v+"%" if v is not None else "Unavailable"
    def line(label,m):
        return f"| {label} | {m['held_meetings']} | {m['did_not_show']} | {m['cancelled_meetings']} | {m['proposals_sent']} | {m['trials_started']} | {rate(m['did_not_show_pct'])} | {rate(m['held_meeting_to_proposal_pct'])} |"
    for k in ("all_visible","previous_complete_week","last_complete_week","current_week_to_date"):
        p=r[k]
        lines.append(line(k.replace("_"," ").capitalize()+(f" ({p['start']} to {p['end']})" if p["start"] else ""),p["overall"]))
    lines.extend(["","## Current week to date by owner","","| Owner ID | Held | DNS | Cancelled | Proposals | Trials | No-show rate | Linked meeting conversion |","|---|---:|---:|---:|---:|---:|---:|---:|"])
    for owner,m in r["current_week_to_date"]["by_owner"].items():
        lines.append(line(owner.replace("|","/"),m))
    lines.extend(["","## Limitations",""]+["- "+x for x in r["limitations"]])
    return "\n".join(lines)+"\n"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--domain",required=True)
    p.add_argument("--confirm-personal-dev-org",action="store_true")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if not a.confirm_personal_dev_org:
        p.error("Confirm isolated personal synthetic Developer Edition")
    try:
        if a.output.exists():
            raise ValueError("Output already exists")
        rows,evidence,m=capture(a.domain,getpass("Consumer Key: "),getpass("Consumer Secret: "))
        report=analyze(rows,m)
        a.output.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".activity-",dir=a.output.parent) as temp:
            folder=Path(temp)/"capture"
            folder.mkdir()
            path=folder/"activity_events.csv"
            with path.open("w",newline="",encoding="utf-8") as f:
                writer=csv.DictWriter(f,fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            ep=folder/"source_evidence.json"
            ep.write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
            m["csv_sha256"]=hashlib.sha256(path.read_bytes()).hexdigest()
            m["evidence_sha256"]=hashlib.sha256(ep.read_bytes()).hexdigest()
            (folder/"manifest.json").write_text(json.dumps(m,indent=2)+"\n",encoding="utf-8")
            (folder/"activity_report.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
            (folder/"activity_report.md").write_text(render(report),encoding="utf-8")
            folder.rename(a.output)
        print(render(report))
        print("Saved:",a.output.resolve())
        return 0
    except (SalesforceError,ValueError,TypeError,KeyError,AttributeError,OSError,ArithmeticError,csv.Error) as exc:
        print(str(exc) if isinstance(exc,(SalesforceError,ValueError)) else "Activity capture failed; verify source contract and local output.")
        return 1

if __name__=="__main__":
    raise SystemExit(main())
