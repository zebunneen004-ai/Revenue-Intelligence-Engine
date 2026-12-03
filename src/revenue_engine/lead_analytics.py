"""Deterministic lead-cohort conversion analytics on normalized synthetic CSV data."""
from __future__ import annotations

import argparse
import csv
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import io
import json
from pathlib import Path
import re

from .salesforce_snapshot import GST

FIELDS = ("lead_id","created_at","is_converted","converted_opportunity_id","country","lead_source","owner_id")
MISSING = "(Not set)"


def load_leads(path, captured_at):
    if captured_at.tzinfo is None or captured_at.utcoffset() is None:
        raise ValueError("Capture timestamp must have a timezone")
    data = Path(path).read_bytes()
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    if tuple(reader.fieldnames or ()) != FIELDS:
        raise ValueError("Unexpected lead columns; normalize explicitly")
    rows, seen = [], set()
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("Malformed lead row")
        row = {k:v.strip() for k,v in row.items()}
        lid = row["lead_id"]
        if not lid or lid in seen:
            raise ValueError("Blank or duplicate lead ID")
        seen.add(lid)
        created = datetime.fromisoformat(row["created_at"].replace("Z","+00:00"))
        if created.tzinfo is None or created.utcoffset() is None or created > captured_at:
            raise ValueError("Invalid or future lead creation timestamp")
        if row["is_converted"] not in ("true","false"):
            raise ValueError("Conversion must be explicitly true or false")
        converted = row["is_converted"] == "true"
        opp = row["converted_opportunity_id"] or None
        if opp and not converted:
            raise ValueError("Unconverted lead has a converted opportunity link")
        if not row["owner_id"]:
            raise ValueError("Missing lead owner ID")
        rows.append({"lead_id":lid,"created_date_gst":created.astimezone(GST).date().isoformat(),
                     "is_converted":converted,"converted_opportunity_id":opp,
                     "country":row["country"] or MISSING,"lead_source":row["lead_source"] or MISSING,
                     "owner_id":row["owner_id"]})
    return rows, hashlib.sha256(data).hexdigest()


def pct(n, d):
    return str((Decimal(n)*100/Decimal(d)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) if d else None


def metrics(rows):
    n = len(rows)
    converted = sum(r["is_converted"] for r in rows)
    linked = [r["converted_opportunity_id"] for r in rows if r["converted_opportunity_id"]]
    return {"leads":n,"converted_leads":converted,"unconverted_leads":n-converted,
            "leads_linked_to_opportunity":len(linked),"converted_without_opportunity":converted-len(linked),
            "distinct_linked_opportunity_ids":len(set(linked)),
            "lead_conversion_pct":pct(converted,n),"lead_to_opportunity_pct":pct(len(linked),n)}


def analyze(rows, captured_at, *, start=None, end=None, country=None, source=None, owner=None):
    if captured_at.tzinfo is None or captured_at.utcoffset() is None:
        raise ValueError("Capture timestamp must have a timezone")
    day = captured_at.astimezone(GST).date()
    if (start and end and start>end) or (start and start>day) or (end and end>day):
        raise ValueError("Invalid creation-cohort dates")
    chosen = [r for r in rows
              if (start is None or r["created_date_gst"]>=start.isoformat())
              and (end is None or r["created_date_gst"]<=end.isoformat())
              and (country is None or r["country"]==country)
              and (source is None or r["lead_source"]==source)
              and (owner is None or r["owner_id"]==owner)]
    total = metrics(chosen)
    groups = {}
    for field in ("country","lead_source","owner_id"):
        by = {}
        for row in chosen:
            by.setdefault(row[field],[]).append(row)
        groups[field] = {key:metrics(value) for key,value in sorted(by.items())}
        for key in ("leads","converted_leads","unconverted_leads","leads_linked_to_opportunity","converted_without_opportunity"):
            if sum(g[key] for g in groups[field].values()) != total[key]:
                raise ValueError("Group reconciliation failed")
    return {"captured_at":captured_at.isoformat(),"reporting_date_gst":day.isoformat(),
            "scope":{"created_from":start.isoformat() if start else None,"created_through":end.isoformat() if end else None,
                     "country":country,"lead_source":source,"owner_id":owner},
            "metrics":total,"breakdowns":groups,"evidence":chosen,
            "limitations":["Synthetic normalized input only; no proof of source completeness.",
              "Creation-date cohort (GST), conversion status observed at capture; not conversion events within the cohort period.",
              "Opportunity-linked leads are counted per lead; distinct linked IDs are not necessarily newly created or won deals.",
              "Country is the lead country, not sales territory; owner and source are capture-time attributes.",
              "Empty denominator is unavailable (null), not zero percent."]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv",type=Path)
    p.add_argument("--captured-at",required=True,type=datetime.fromisoformat)
    p.add_argument("--start",type=date.fromisoformat)
    p.add_argument("--end",type=date.fromisoformat)
    p.add_argument("--country")
    p.add_argument("--source")
    p.add_argument("--owner")
    args=p.parse_args()
    try:
        rows,digest=load_leads(args.csv,args.captured_at)
        result=analyze(rows,args.captured_at,start=args.start,end=args.end,country=args.country,source=args.source,owner=args.owner)
        result["input_sha256"]=digest
        result["input_kind"]="operator_supplied_synthetic_csv"
        print(json.dumps({k:v for k,v in result.items() if k!="evidence"},indent=2))
        return 0
    except (ValueError,OSError,csv.Error,ArithmeticError):
        print("Lead analysis failed: verify normalized CSV, unique IDs, conversion flags and capture/cohort dates.")
        return 1


if __name__=="__main__":
    raise SystemExit(main())
