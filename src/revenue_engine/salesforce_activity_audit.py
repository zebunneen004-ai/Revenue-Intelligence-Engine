"""Independently audit a local synthetic Salesforce activity capture. No CRM or model calls."""
from __future__ import annotations
import argparse
import csv
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import re

GST = timezone(timedelta(hours=4))
FIELDS = ("activity_id", "owner_id", "kind", "occurred_on", "outcome", "meeting_id")
OUTCOMES = {"HELD": "held", "DNS": "did_not_show", "CANCELLED": "cancelled"}
METRICS = {("meeting", "held"): "held_meetings",
           ("meeting", "did_not_show"): "did_not_show",
           ("meeting", "cancelled"): "cancelled_meetings",
           ("proposal", "sent"): "proposals_sent",
           ("trial", "started"): "trials_started"}

def require(condition, message):
    if not condition:
        raise ValueError(message)

def instant(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(dt.tzinfo is not None, "Missing timestamp offset")
    return dt

def percent(n, d):
    return format((Decimal(n) * 100 / d).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f") if d else None

def reconstruct(evidence, end):
    """Rebuild normalized rows independently of the production parser."""
    keys, ids, meetings, pending, rows = set(), set(), {}, [], {}
    for item in evidence:
        oid, owner = item["record_id"], item["owner_id"]
        require(all(isinstance(v, str) and v and v.strip() == v for v in (oid, owner)), "Invalid evidence identity")
        require(oid not in ids, "Duplicate source record")
        ids.add(oid)
        if item["object"] == "Event":
            m = re.fullmatch(r"SYN - ACTIVITY - MEETING ([A-Z][A-Z0-9]{0,15}) (HELD|DNS|CANCELLED)", item["subject"])
            require(m is not None, "Invalid meeting subject")
            key, outcome = m.groups()
            start, finish = instant(item["start_utc"]), instant(item["end_utc"])
            require(start < finish <= end, "Invalid meeting timestamp")
            meetings[key] = (oid, outcome, finish)
            rows[oid] = dict(zip(FIELDS, (oid, owner, "meeting", start.astimezone(GST).date().isoformat(), OUTCOMES[outcome], "")))
        elif item["object"] == "Task":
            m = re.fullmatch(r"SYN - ACTIVITY - (PROPOSAL|TRIAL) ([A-Z][A-Z0-9]{0,15}) (?:LINK ([A-Z][A-Z0-9]{0,15})|UNLINKED)", item["subject"])
            require(m is not None and item["status"] == "Completed", "Invalid task evidence")
            kind, key, link = m.groups()
            finish = instant(item["completed_utc"])
            require(finish <= end, "Future task timestamp")
            pending.append((oid, owner, kind, link, finish))
        else:
            raise ValueError("Unexpected source object")
        require(key not in keys, "Duplicate activity key")
        keys.add(key)
    for oid, owner, kind, link, finish in pending:
        meeting_id = ""
        if link:
            require(link in meetings, "Unknown linked meeting")
            meeting_id, outcome, meeting_end = meetings[link]
            require(outcome == "HELD" and meeting_end <= finish, "Invalid linked meeting chronology")
        rows[oid] = dict(zip(FIELDS, (oid, owner, kind.lower(), finish.astimezone(GST).date().isoformat(), "sent" if kind == "PROPOSAL" else "started", meeting_id)))
    return rows

def audit(folder):
    m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    report = json.loads((folder / "activity_report.json").read_text(encoding="utf-8"))
    checks = []
    def check(label, condition):
        require(condition, "FAIL: " + label)
        checks.append(label)
    check("capture contract", m["schema_version"] == 1 and m["source"] == "synthetic_salesforce_activity_snapshot" and m["scope"] == "synthetic-explicit-subject-activity-v1")
    check("recorded read-only flags", m["write_flags"].keys() == {"Task", "Event"} and all(set(f) == {"createable", "updateable", "deletable"} and all(v is False for v in f.values()) for f in m["write_flags"].values()))
    start, end = instant(m["capture_start_utc"]), instant(m["capture_end_utc"])
    day = date.fromisoformat(m["reporting_date_gst"])
    check("capture chronology", start <= end and start.astimezone(GST).date() == end.astimezone(GST).date() == day)
    for name, key in (("activity_events.csv", "csv_sha256"), ("source_evidence.json", "evidence_sha256")):
        check(name + " hash", hashlib.sha256((folder / name).read_bytes()).hexdigest() == m[key])
    evidence = json.loads((folder / "source_evidence.json").read_text(encoding="utf-8"))
    check("source object counts", bool(evidence) and m["record_counts"] == {obj: sum(x["object"] == obj for x in evidence) for obj in ("Event", "Task")})
    rows = reconstruct(evidence, end)
    with (folder / "activity_events.csv").open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        check("normalized CSV schema", tuple(reader.fieldnames or ()) == FIELDS)
        records = list(reader)
    check("normalized record identity and fields", len(records) == len(rows) and {r["activity_id"]: r for r in records} == rows)
    owners = sorted({r["owner_id"] for r in rows.values()})
    check("report source and date", report["source"] == m["source"] and report["as_of"] == day.isoformat())
    check("report owner universe", report["owners"] == owners)
    monday = day - timedelta(days=day.weekday())
    windows = {"all_visible": (None, day), "previous_complete_week": (monday-timedelta(days=14), monday-timedelta(days=8)), "last_complete_week": (monday-timedelta(days=7), monday-timedelta(days=1)), "current_week_to_date": (monday, day)}
    def metrics(chosen):
        result = {k: 0 for k in METRICS.values()}
        for r in chosen:
            result[METRICS[r["kind"], r["outcome"]]] += 1
        held = {r["activity_id"] for r in chosen if (r["kind"], r["outcome"]) == ("meeting", "held")}
        linked = [r for r in rows.values() if r["kind"] == "proposal" and r["meeting_id"] in held]
        converted = len({r["meeting_id"] for r in linked})
        attended = result["held_meetings"] + result["did_not_show"]
        return {**result, "attendance_denominator": attended, "did_not_show_pct": percent(result["did_not_show"], attended),
                "held_meetings_with_linked_proposal": converted, "held_meeting_to_proposal_pct": percent(converted, len(held)),
                "event_evidence_ids": sorted(r["activity_id"] for r in chosen),
                "linked_proposal_evidence_ids": sorted(r["activity_id"] for r in linked)}
    for label, (lo, hi) in windows.items():
        p = report[label]
        check(label + " dates", p["start"] == (lo.isoformat() if lo else None) and p["end"] == hi.isoformat())
        chosen = [r for r in rows.values() if (lo is None or r["occurred_on"] >= lo.isoformat()) and r["occurred_on"] <= hi.isoformat()]
        check(label + " overall metrics and evidence", p["overall"] == metrics(chosen))
        check(label + " owner membership", set(p["by_owner"]) == set(owners))
        for owner in owners:
            check(label + " owner metrics and evidence: " + owner, p["by_owner"][owner] == metrics([r for r in chosen if r["owner_id"] == owner]))
    return checks

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("capture", type=Path)
    args = p.parse_args()
    try:
        checks = audit(args.capture)
        for label in checks:
            print("PASS:", label)
        print(f"PASS — {len(checks)} independent activity checks.")
        print("Scope: saved evidence, normalized CSV, manifest hashes, report periods, counts, rates and evidence IDs. Not source authenticity, visibility completeness, original IsClosed value or Markdown narrative.")
        return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error, ArithmeticError) as exc:
        print("Activity audit failed:", exc)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
