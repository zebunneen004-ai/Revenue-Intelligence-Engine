"""Weekly sales activity analysis on explicitly fictional or operator-supplied synthetic events."""
from __future__ import annotations
import argparse
import csv
import json
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

FIELDS=("activity_id","owner_id","kind","occurred_on","outcome","meeting_id")
OUTCOMES={"meeting":{"held","did_not_show","cancelled"},
          "proposal":{"sent"},"trial":{"started"}}
METRICS=("held_meetings","did_not_show","cancelled_meetings","proposals_sent","trials_started")

def validate(rows,as_of):
    if not isinstance(as_of,date):
        raise ValueError("Explicit observation date required")
    events={}
    for raw in rows:
        if set(raw)!=set(FIELDS) or any(not isinstance(raw[k],str) for k in FIELDS):
            raise ValueError("Unexpected activity fields")
        r={k:raw[k].strip() for k in FIELDS}
        if not r["activity_id"] or not r["owner_id"] or r["activity_id"] in events:
            raise ValueError("Missing owner/identity or duplicate activity")
        day=date.fromisoformat(r["occurred_on"])
        if day>as_of or day.isoformat()!=r["occurred_on"]:
            raise ValueError("Invalid or future activity date")
        if r["kind"] not in OUTCOMES or r["outcome"] not in OUTCOMES[r["kind"]]:
            raise ValueError("Unsupported activity kind or outcome")
        if r["kind"]=="meeting" and r["meeting_id"]:
            raise ValueError("Meeting cannot link to another meeting")
        events[r["activity_id"]]=r
    for r in events.values():
        link=r["meeting_id"]
        if link:
            meeting=events.get(link)
            if not meeting or meeting["kind"]!="meeting" or meeting["outcome"]!="held" or meeting["occurred_on"]>r["occurred_on"]:
                raise ValueError("Invalid linked held meeting or event chronology")
    return events

def pct(n,d):
    return str((Decimal(n)*100/d).quantize(Decimal(".01"),rounding=ROUND_HALF_UP)) if d else None

def aggregate(events,chosen,as_of):
    counts={"held_meetings":0,"did_not_show":0,"cancelled_meetings":0,"proposals_sent":0,"trials_started":0}
    mapping={("meeting","held"):"held_meetings",("meeting","did_not_show"):"did_not_show",
             ("meeting","cancelled"):"cancelled_meetings",("proposal","sent"):"proposals_sent",
             ("trial","started"):"trials_started"}
    for r in chosen:
        counts[mapping[r["kind"],r["outcome"]]]+=1
    held={r["activity_id"] for r in chosen if r["kind"]=="meeting" and r["outcome"]=="held"}
    linked=[r for r in events.values() if r["kind"]=="proposal" and r["meeting_id"] in held and r["occurred_on"]<=as_of.isoformat()]
    proposed={r["meeting_id"] for r in linked}
    attended=counts["held_meetings"]+counts["did_not_show"]
    return {**counts,"attendance_denominator":attended,
            "did_not_show_pct":pct(counts["did_not_show"],attended),
            "held_meetings_with_linked_proposal":len(proposed),
            "held_meeting_to_proposal_pct":pct(len(proposed),len(held)),
            "event_evidence_ids":sorted(r["activity_id"] for r in chosen),
            "linked_proposal_evidence_ids":sorted(r["activity_id"] for r in linked)}

def analyze(rows,week_start,as_of,*,source):
    if source not in ("fictional_demo","operator_supplied_synthetic_csv"):
        raise ValueError("Synthetic inputs only")
    end=week_start+timedelta(days=6)
    if as_of<end:
        raise ValueError("Observation date must cover complete reporting week")
    events=validate(rows,as_of)
    owners=sorted({r["owner_id"] for r in events.values()})
    def period(start):
        end=start+timedelta(days=6)
        chosen=[r for r in events.values() if start.isoformat()<=r["occurred_on"]<=end.isoformat()]
        overall=aggregate(events,chosen,as_of)
        by_owner={o:aggregate(events,[r for r in chosen if r["owner_id"]==o],as_of) for o in owners}
        for k in (*METRICS,"held_meetings_with_linked_proposal"):
            if sum(r[k] for r in by_owner.values())!=overall[k]:
                raise ValueError("Owner reconciliation failed")
        return {"start":start.isoformat(),"end":end.isoformat(),"overall":overall,"by_owner":by_owner}
    previous=period(week_start-timedelta(days=7))
    current=period(week_start)
    delta={k:current["overall"][k]-previous["overall"][k] for k in METRICS}
    return {"schema_version":1,"source":source,"as_of":as_of.isoformat(),"current":current,"previous":previous,
            "delta":delta,"owners":owners,"evidence":[events[k] for k in sorted(events)],
            "limitations":["Synthetic events only; not Salesforce capture, employer activity or source completeness evidence.",
             "Activity counts use occurrence date in inclusive seven-day windows, attributed to event owner.",
             "Did-not-show rate excludes cancelled meetings; denominator is held plus did-not-show.",
             "Meeting-to-proposal rate uses unique held meetings with an explicit linked sent proposal observed through as_of, attributed to meeting owner, not proposal owner.",
             "Cohorts can have unequal follow-up time; event counts and cohort conversion are distinct. Multiple proposals for one meeting count once toward conversion.",
             "Unlinked proposals count as sent events, not conversions. Zero denominators produce unavailable rates.",
             "Activity is not revenue attribution, quota attainment or evidence of company performance."]}

def demo():
    # Explicit fictional event ledger, distinct from all Salesforce captures.
    rows=[]
    def event(i,owner,kind,day,outcome,meeting=""):
        rows.append(dict(zip(FIELDS,(i,owner,kind,day,outcome,meeting))))
    for j,owner in enumerate(("DEMO-REP-A","DEMO-REP-B","DEMO-REP-C"),1):
        event(f"OLD-M{j}",owner,"meeting","2026-12-02","held")
        event(f"OLD-N{j}",owner,"meeting","2026-12-03","did_not_show")
        event(f"NEW-M{j}",owner,"meeting","2026-12-08","held")
    event("OLD-P1","DEMO-REP-A","proposal","2026-12-04","sent","OLD-M1")
    event("NEW-M4","DEMO-REP-A","meeting","2026-12-09","held")
    event("NEW-M5","DEMO-REP-B","meeting","2026-12-10","held")
    event("NEW-N1","DEMO-REP-C","meeting","2026-12-09","did_not_show")
    event("NEW-C1","DEMO-REP-B","meeting","2026-12-11","cancelled")
    event("NEW-P1","DEMO-REP-A","proposal","2026-12-09","sent","NEW-M1")
    event("NEW-P2","DEMO-REP-B","proposal","2026-12-10","sent","NEW-M1")
    event("NEW-P3","DEMO-REP-B","proposal","2026-12-11","sent","NEW-M5")
    event("NEW-P4","DEMO-REP-C","proposal","2026-12-12","sent")
    event("NEW-P5","DEMO-REP-A","proposal","2026-12-13","sent","OLD-M2")
    event("FOLLOW-P1","DEMO-REP-C","proposal","2026-12-14","sent","NEW-M3")
    event("NEW-T1","DEMO-REP-A","trial","2026-12-12","started","NEW-M4")
    return rows,date(2026,12,7),date(2026,12,14)

def render(r):
    def rate(v):
        return v+"%" if v is not None else "Unavailable"
    a,b=r["previous"],r["current"]
    lines=["# Weekly sales activity — synthetic demonstration","",
           f"Current window: {b['start']} to {b['end']} | Previous: {a['start']} to {a['end']} | Observed through: {r['as_of']}.","",
           "| Metric | Previous | Current | Change |","|---|---:|---:|---:|"]
    for k in METRICS:
        lines.append(f"| {k.replace('_',' ').capitalize()} | {a['overall'][k]} | {b['overall'][k]} | {r['delta'][k]:+d} |")
    lines.extend(["",f"Current did-not-show rate: {rate(b['overall']['did_not_show_pct'])}.",
                  f"Current held-meeting-to-linked-proposal rate: {rate(b['overall']['held_meeting_to_proposal_pct'])} ({b['overall']['held_meetings_with_linked_proposal']}/{b['overall']['held_meetings']}).","",
                  "| Synthetic rep | Held | Did not show | Cancelled | Proposals | Trials | No-show rate | Meeting-to-proposal |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"])
    for owner,m in b["by_owner"].items():
        name=owner.replace("|","/").replace("\n"," ").replace("\r"," ")
        lines.append(f"| {name} | {m['held_meetings']} | {m['did_not_show']} | {m['cancelled_meetings']} | {m['proposals_sent']} | {m['trials_started']} | {rate(m['did_not_show_pct'])} | {rate(m['held_meeting_to_proposal_pct'])} |")
    lines.extend(["","## Definitions and limitations",""]+["- "+x for x in r["limitations"]])
    return "\n".join(lines)+"\n"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo",action="store_true")
    mode.add_argument("--csv",type=Path)
    p.add_argument("--week-start",type=date.fromisoformat)
    p.add_argument("--as-of",type=date.fromisoformat)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.demo and (a.week_start or a.as_of):
        p.error("Demo dates are fixed")
    if not a.demo and not (a.week_start and a.as_of):
        p.error("CSV requires explicit week start and observation date")
    try:
        if a.demo:
            rows,start,as_of=demo()
        else:
            with a.csv.open(encoding="utf-8-sig",newline="") as f:
                reader=csv.DictReader(f,strict=True)
                if tuple(reader.fieldnames or ())!=FIELDS:
                    raise ValueError("Unexpected CSV columns")
                rows=list(reader)
            start,as_of=a.week_start,a.as_of
        result=analyze(rows,start,as_of,source="fictional_demo" if a.demo else "operator_supplied_synthetic_csv")
        a.output.mkdir(parents=True,exist_ok=False)
        (a.output/"activity_report.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
        (a.output/"activity_report.md").write_text(render(result),encoding="utf-8")
        if a.demo:
            with (a.output/"fictional_activity_events.csv").open("w",encoding="utf-8",newline="") as f:
                writer=csv.DictWriter(f,fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(rows)
        print(render(result))
        print("Saved:",a.output.resolve())
        return 0
    except (ValueError,TypeError,KeyError,OSError,csv.Error,ArithmeticError) as exc:
        print("Activity report failed:",exc)
        return 1

if __name__=="__main__":
    raise SystemExit(main())
