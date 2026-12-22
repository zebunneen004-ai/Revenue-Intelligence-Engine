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

def audit_history(report,previous_manifest,previous_rows,previous_advanced,manifest,rows,advanced):
    """Reconstruct endpoint movements and compare reported history/evidence."""
    checks=[]
    def check(name,actual,expected):
        if actual!=expected:
            raise ValueError("Mismatch: "+name)
        checks.append(name)
    start=date.fromisoformat(previous_manifest["as_of"])
    end=date.fromisoformat(manifest["as_of"])
    if start>=end or previous_manifest["scope"]!=manifest["scope"] or previous_manifest["currency"]!=manifest["currency"]:
        raise ValueError("Incompatible historical endpoints")
    h=report["history"]
    details=h["history"]
    old={r["opportunity_id"]:r for r in previous_rows}
    new={r["opportunity_id"]:r for r in rows}
    cash=lambda v:f"{manifest['currency']} {Decimal(v)/100:,.2f}"
    def amount(r):
        return int(r["amount_minor_units"])
    def opened(r):
        return r is not None and r["status"]=="open"
    def open_amount(r):
        return amount(r) if opened(r) else 0
    opening=sum(map(open_amount,old.values()))
    closing=sum(map(open_amount,new.values()))
    check("historical dates", (details["previous_date"],details["current_date"],details["days"]), (start.isoformat(),end.isoformat(),(end-start).days))
    check("historical scope",h["query"]["historical_overview"],{"previous_date":start.isoformat(),"current_date":end.isoformat(),"scope":manifest["scope"]})
    check("historical opening",details["opening"],cash(opening))
    check("historical closing",details["closing"],cash(closing))
    check("historical net",details["net"],cash(closing-opening))
    labels={"newly_observed_open":"Newly observed open deals","reopened":"Reopened deals",
            "closed_won":"Removed from pipeline: won","closed_lost":"Removed from pipeline: lost",
            "missing_from_current":"Missing from latest capture (investigate)",
            "amount_increase":"Increased deal values","amount_decrease":"Decreased deal values"}
    evidence=[]; slips=[]; closures=[]
    for oid in sorted(old.keys()|new.keys()):
        x,y=old.get(oid),new.get(oid)
        before,after=open_amount(x),open_amount(y)
        if opened(x) and opened(y):
            if y["close_date"]>x["close_date"]:
                slips.append({"opportunity_id":oid,"previous_close":x["close_date"],"current_close":y["close_date"],
                    "days_pushed":(date.fromisoformat(y["close_date"])-date.fromisoformat(x["close_date"])).days,
                    "crossed_month":x["close_date"][:7]!=y["close_date"][:7],"current_amount_minor_units":amount(y)})
            if before==after:
                continue
            kind="amount_increase" if after>before else "amount_decrease"
        elif opened(y):
            kind="newly_observed_open" if x is None else "reopened"
        elif opened(x):
            kind="missing_from_current" if y is None else "closed_"+y["status"]
            if y is not None:
                closures.append({"opportunity_id":oid,"status":y["status"],"current_amount_minor_units":amount(y),"prior_open_minor_units":amount(x)})
        else:
            continue
        if kind not in labels:
            raise ValueError("Unknown endpoint transition")
        evidence.append({"opportunity_id":oid,"previous_status":x["status"] if x else None,"current_status":y["status"] if y else None,
                         "opening_cents":before,"closing_cents":after,"movement":kind,"delta_cents":after-before})
    rows_expected=[]
    for key,label in labels.items():
        chosen=[r for r in evidence if r["movement"]==key]
        rows_expected.append({"label":label,"count":len(chosen),"change":cash(sum(r["delta_cents"] for r in chosen))})
    check("historical movement rows",details["rows"],rows_expected)
    check("historical movement evidence",h["evidence"],evidence)
    check("historical bridge reconciliation",opening+sum(r["delta_cents"] for r in evidence),closing)
    gross=sum(r["delta_cents"] for r in evidence if r["movement"] in ("newly_observed_open","reopened","amount_increase"))
    check("historical positive endpoint movement",details["gross"],cash(gross))
    check("historical later close dates",details["close_date_pushes"],slips)
    check("historical observed closures",details["observed_closures"],closures)
    month=end.isoformat()[:7]
    def forecast(rs):
        return {k:amount(r) for k,r in rs.items() if opened(r) and r["forecast_category"] in ("Commit","Best Case") and r["close_date"][:7]==month}
    a,b=forecast(old),forecast(new)
    f=h["fixed_month_forecast"]
    check("fixed-month forecast aggregates",(f["month"],f["opening_minor_units"],f["closing_minor_units"],f["delta_minor_units"]),
          (month,sum(a.values()),sum(b.values()),sum(b.values())-sum(a.values())))
    # Compare IDs and values, including zero-value entry and exit events.
    expected={k:(a.get(k,0),b.get(k,0),b.get(k,0)-a.get(k,0)) for k in a.keys()|b.keys() if (k in a)!=(k in b) or a.get(k,0)!=b.get(k,0)}
    actual=f["evidence"]
    check("forecast movement evidence identity",len(actual),len(expected))
    check("forecast movement evidence values",{r["opportunity_id"]:(r["before"],r["after"],r["delta"]) for r in actual},expected)
    check("forecast evidence copies",details["forecast_evidence"],actual)
    def high(rs,adv,day):
        return {k:amount(r) for k,r in rs.items() if opened(r) and (date.fromisoformat(r["close_date"])<day or
             (r["forecast_category"] in ("Commit","Best Case") and not adv[k]["next_step_present"]))}
    a,b=high(old,previous_advanced,start),high(new,advanced,end)
    r=details["review_change"]
    check("high-priority history aggregates",(r["previous_count"],r["current_count"],r["entered"],r["left"],
        r["previous_affected_minor_units"],r["current_affected_minor_units"],r["delta_minor_units"]),
        (len(a),len(b),len(b.keys()-a.keys()),len(a.keys()-b.keys()),sum(a.values()),sum(b.values()),sum(b.values())-sum(a.values())))
    return checks

def audit_supplements(report,activity=None,creation=None):
    from .overview_supplements import source_packet
    supplied={k:v for k,v in (("activity",activity),("creation",creation)) if v is not None}
    embedded=report.get("supplements",{})
    if set(supplied)!=set(embedded):
        raise ValueError("Mismatch: supplementary capture membership; supply all original capture folders")
    if not supplied:
        if report.get("schema_version")==2:
            raise ValueError("Missing supplementary captures")
        return []
    if report.get("schema_version")!=2 or report.get("same_dev_org_operator_confirmed") is not True:
        raise ValueError("Mismatch: supplementary report contract")
    checks=["supplement membership and operator declaration"]
    for kind,folder in supplied.items():
        packet=source_packet(kind,folder)
        if embedded[kind]!=packet:
            raise ValueError("Mismatch: "+kind+" supplementary source packet")
        checks.append(kind+" audited source packet")
        if kind=="creation":
            if packet["report"]["currency"]!=report["currency"]:
                raise ValueError("Mismatch: creation currency")
            checks.append("creation currency")
    return checks

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot",type=Path)
    p.add_argument("--lead-snapshot",type=Path)
    p.add_argument("--activity-capture",type=Path)
    p.add_argument("--creation-capture",type=Path)
    p.add_argument("--report",type=Path,required=True)
    p.add_argument("--previous-snapshot",type=Path)
    p.add_argument("--confirm-comparable-captures",action="store_true")
    args=p.parse_args()
    if bool(args.previous_snapshot)!=args.confirm_comparable_captures:
        p.error("Use previous snapshot and comparable-captures confirmation together")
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
        if args.previous_snapshot:
            pm,pr,pa=load_opps(args.previous_snapshot)
            checks.extend(audit_history(report,pm,pr,pa,m,rows,a))
        checks.extend(audit_supplements(report,args.activity_capture,args.creation_capture))
        for name in checks:
            print("PASS:",name)
        print(f"PASS — {len(checks)} independent aggregate checks.")
        if args.activity_capture or args.creation_capture:
            print("Supplementary packets independently re-audited and compared to original files; underlying source audit checks not included in the displayed count.")
        print("Scope: current aggregates"+(" and historical endpoint aggregates, movement records and forecast evidence values" if args.previous_snapshot else "")+". Narrative, current query evidence and historical review flags per record are not audited.")
        return 0
    except (OSError,ValueError,KeyError,TypeError,ArithmeticError,csv.Error) as exc:
        print("Audit failed:",str(exc))
        return 1

if __name__=="__main__":
    raise SystemExit(main())
