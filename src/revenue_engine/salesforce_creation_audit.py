"""Audit saved synthetic opportunity creation cohorts independently of the report builder."""
from __future__ import annotations
import argparse
import csv
from datetime import date, datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path

FIELDS = ("opportunity_id","created_date_gst","owner_id","opportunity_type","status","amount_minor_units")
GST = timezone(timedelta(hours=4))

def audit(folder):
    m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    report = json.loads((folder / "creation_report.json").read_text(encoding="utf-8"))
    checks = []
    def check(label, condition):
        if not condition:
            raise ValueError("Mismatch: " + label)
        checks.append(label)
    check("capture contract", m["schema_version"] == 1 and m["source"] == "synthetic_salesforce_creation_snapshot" and m["scope"] == "synthetic-opportunity-creation-cohorts-v1")
    check("recorded read-only flags", set(m["write_flags"]) == {"createable","updateable","deletable"} and all(v is False for v in m["write_flags"].values()))
    start = datetime.fromisoformat(m["capture_start_utc"])
    finish = datetime.fromisoformat(m["capture_end_utc"])
    day = date.fromisoformat(m["reporting_date_gst"])
    check("capture chronology", start.tzinfo is not None and finish.tzinfo is not None and start <= finish and start.astimezone(GST).date() == finish.astimezone(GST).date() == day)
    check("currency declaration", m["currency_source"] in {"record_currency","operator_confirmed_single_currency"} and isinstance(m["currency"],str) and len(m["currency"]) == 3 and m["currency"].isalpha() and m["currency"].isupper())
    raw = (folder / "creation_cohort.csv").read_bytes()
    check("source CSV hash", hashlib.sha256(raw).hexdigest() == m["csv_sha256"])
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8"),newline=""), strict=True)
    check("CSV schema", tuple(reader.fieldnames or ()) == FIELDS)
    rows = list(reader)
    check("record count and unique identities", bool(rows) and len(rows) == m["records"] and len({r["opportunity_id"] for r in rows}) == len(rows))
    for r in rows:
        d = date.fromisoformat(r["created_date_gst"])
        amount = int(r["amount_minor_units"])
        if (set(r) != set(FIELDS) or any(not isinstance(r[k],str) or not r[k] or r[k] != r[k].strip() for k in FIELDS)
                or d.isoformat() != r["created_date_gst"] or d > day
                or str(amount) != r["amount_minor_units"] or not 0 <= amount < 100000000000000
                or r["status"] not in {"open","won","lost"}):
            raise ValueError("Invalid normalized record")
        r["amount_minor_units"] = amount
    check("normalized field validity", True)
    check("report date, source and currency", (report["reporting_date_gst"],report["source"],report["currency"]) == (day.isoformat(),m["source"],m["currency"]))
    def aggregate(rs):
        return {"created_count":len(rs), "current_amount_minor_units":sum(r["amount_minor_units"] for r in rs),
                "open_count":sum(r["status"] == "open" for r in rs),
                "won_count":sum(r["status"] == "won" for r in rs),
                "lost_count":sum(r["status"] == "lost" for r in rs),
                "current_open_minor_units":sum(r["amount_minor_units"] for r in rs if r["status"] == "open")}
    check("all visible totals", report["all_visible"] == aggregate(rows))
    monday = day - timedelta(days=day.weekday())
    windows = {"previous_week":(monday-timedelta(days=14),monday-timedelta(days=8)),
               "last_complete_week":(monday-timedelta(days=7),monday-timedelta(days=1)),
               "current_week_to_date":(monday,day)}
    totals = {}
    for label,(lo,hi) in windows.items():
        p = report[label]
        selected = [r for r in rows if lo.isoformat() <= r["created_date_gst"] <= hi.isoformat()]
        totals[label] = aggregate(selected)
        check(label+" dates", (p["start"],p["end"]) == (lo.isoformat(),hi.isoformat()))
        check(label+" totals", p["metrics"] == totals[label])
        check(label+" evidence", p["evidence_ids"] == sorted(r["opportunity_id"] for r in selected))
        for field,key in (("owner_id","by_owner"),("opportunity_type","by_type")):
            groups = {v:aggregate([r for r in selected if r[field] == v]) for v in sorted({r[field] for r in selected})}
            check(label+" "+key, p[key] == groups)
    check("complete week delta", report["complete_week_delta"] == {k:totals["last_complete_week"][k]-totals["previous_week"][k] for k in totals["last_complete_week"]})
    return checks

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("capture",type=Path)
    a = p.parse_args()
    try:
        checks = audit(a.capture)
        for label in checks:
            print("PASS:",label)
        print(f"PASS — {len(checks)} independent creation-cohort checks.")
        print("Scope: saved normalized CSV, manifest consistency and hash, report windows, totals, groups and evidence IDs. Not original CRM fields, source authenticity, visibility completeness, creation-time values or Markdown narrative.")
        return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,csv.Error,ArithmeticError) as exc:
        print("Creation audit failed:",exc)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
