"""Independent source-record audit of Sales Overview aggregate fields.

Standard library only: no import from the report builder or query engine.
Verifies capture hashes against manifests, not source authenticity.
"""
import argparse
import csv
import hashlib
import io
import json
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

def read(folder,name,manifest,key):
    raw=(folder/name).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=manifest[key]:
        raise ValueError("Hash mismatch: "+name)
    return raw

def csv_rows(raw):
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""),strict=True))

def load_opps(folder):
    m=json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    rows=csv_rows(read(folder,"commercial_details.csv",m,"commercial_details_sha256"))
    a=json.loads(read(folder,"advanced_fields.json",m,"advanced_fields_sha256"))
    if len({r["opportunity_id"] for r in rows})!=len(rows) or set(a)!={r["opportunity_id"] for r in rows}:
        raise ValueError("Opportunity identity mismatch")
    return m,rows,a

def audit(report,manifest,rows,advanced,leads=None,lead_date=None):
    checked=[]
    def check(name,actual,expected):
        if actual!=expected:
            raise ValueError("Mismatch: "+name)
        checked.append(name)
    day=date.fromisoformat(manifest["as_of"])
    next_month=date(day.year+(day.month==12),day.month%12+1,1)
    check("report date",report["opportunity_date"],day.isoformat())
    check("currency",report["currency"],manifest["currency"])
    check("lead date",report["lead_date"],lead_date)
    opened=[r for r in rows if r["status"]=="open"]
    def value(r):
        return int(r["amount_minor_units"])
    def agg(rs):
        return {"count":len(rs),"amount_minor_units":sum(map(value,rs))}
    def weight(rs):
        values=[(value(r),advanced[r["opportunity_id"]]["probability"]) for r in rs]
        covered=sum(p is not None for _,p in values)
        total=None if covered!=len(rs) else int(sum((Decimal(v)*Decimal(p)/100 for v,p in values),Decimal(0)).quantize(Decimal("1"),rounding=ROUND_HALF_UP))
        return {**agg(rs),"weighted_minor_units":total,"probability_covered_count":covered}
    def missing(r):
        return not advanced[r["opportunity_id"]]["next_step_present"]
    def close(r):
        return date.fromisoformat(r["close_date"])
    def high(r):
        return close(r)<day or (r["forecast_category"] in ("Commit","Best Case") and missing(r))
    check("open",report["open"],agg(opened))
    check("weighted",report["weighted"],weight(opened))
    check("high priority",report["high_priority"],agg([r for r in opened if high(r)]))
    check("missing next step",report["missing_next_step"],agg([r for r in opened if missing(r)]))
    scopes={"current_month_remaining":[r for r in opened if day<=close(r)<next_month],
            "next_90_days":[r for r in opened if day<=close(r)<day+timedelta(days=90)],
            "past_due":[r for r in opened if close(r)<day]}
    for name,rs in scopes.items():
        check("period "+name,report["periods"][name],agg(rs))
        if name!="past_due":
            for cat in ("Commit","Best Case"):
                check(name+" "+cat,report["forecast"][name][cat],agg([r for r in rs if r["forecast_category"]==cat]))
    for field,raw_key,weight_key in (("market","markets","market_weighted"),("owner_id","owners","owner_weighted")):
        groups={k:[r for r in opened if r[field]==k] for k in {r[field] for r in opened}}
        check(raw_key+" membership",set(report[raw_key]),set(groups))
        check(weight_key+" membership",set(report[weight_key]),set(groups))
        for key,rs in sorted(groups.items()):
            check(raw_key+" "+key,report[raw_key][key],agg(rs))
            check(weight_key+" "+key,report[weight_key][key],weight(rs))
    if leads is None:
        check("lead unavailable",report["leads"],None)
    else:
        def pct(n,d):
            return str((Decimal(n)*100/d).quantize(Decimal(".01"),rounding=ROUND_HALF_UP)) if d else None
        def lead_metrics(rs):
            n=len(rs)
            c=sum(r["is_converted"]=="true" for r in rs)
            linked=[r["converted_opportunity_id"] for r in rs if r["converted_opportunity_id"]]
            return {"leads":n,"converted_leads":c,"unconverted_leads":n-c,"leads_linked_to_opportunity":len(linked),
                    "converted_without_opportunity":c-len(linked),"distinct_linked_opportunity_ids":len(set(linked)),
                    "lead_conversion_pct":pct(c,n),"lead_to_opportunity_pct":pct(len(linked),n)}
        if len({r["lead_id"] for r in leads})!=len(leads) or any(r["is_converted"] not in ("true","false") for r in leads):
            raise ValueError("Invalid lead records")
        check("lead totals",report["leads"],lead_metrics(leads))
        groups={k:[r for r in leads if (r["country"] or "(Not set)")==k] for k in {r["country"] or "(Not set)" for r in leads}}
        check("lead group membership",set(report["lead_groups"]),set(groups))
        for key,rs in sorted(groups.items()):
            check("lead country "+key,report["lead_groups"][key],lead_metrics(rs))
    return checked

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot",type=Path)
    p.add_argument("--lead-snapshot",type=Path)
    p.add_argument("--report",type=Path,required=True)
    args=p.parse_args()
    try:
        m,rows,a=load_opps(args.snapshot)
        report=json.loads(args.report.read_text(encoding="utf-8"))
        leads=None
        lead_date=None
        if args.lead_snapshot:
            lm=json.loads((args.lead_snapshot/"manifest.json").read_text(encoding="utf-8"))
            leads=csv_rows(read(args.lead_snapshot,"leads.csv",lm,"csv_sha256"))
            lead_date=lm["reporting_date_gst"]
        checks=audit(report,m,rows,a,leads,lead_date)
        for name in checks:
            print("PASS:",name)
        print(f"PASS — {len(checks)} independent aggregate checks.")
        print("Scope: current aggregate fields only; historical movements, narrative and per-record evidence are not audited by this command.")
        return 0
    except (OSError,ValueError,KeyError,TypeError,ArithmeticError,csv.Error) as exc:
        print("Audit failed:",str(exc))
        return 1

if __name__=="__main__":
    raise SystemExit(main())
