"""Read-only synthetic Opportunity creation-cohort capture and reporting."""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from functools import partial
from getpass import getpass
import hashlib
import json
from pathlib import Path
import tempfile

from .salesforce_readonly import SalesforceError, request_json, validate_origin
from .salesforce_snapshot import VERSION, GST, CURRENCIES, query_all
from .commercial_brief import money

REQUIRED=("Id","Name","CreatedDate","OwnerId","Amount","IsClosed","IsWon","Type")
FIELDS=("opportunity_id","created_date_gst","owner_id","opportunity_type","status","amount_minor_units")
SCOPE="synthetic-opportunity-creation-cohorts-v1"

def normalize(records,finished,currency,currency_field):
    seen=set()
    rows=[]
    for r in records:
        if not isinstance(r,dict) or not set(REQUIRED)<=r.keys():
            raise ValueError("Incomplete opportunity record")
        if not isinstance(r["Name"],str) or not r["Name"].startswith("SYN - "):
            raise ValueError("Record outside synthetic scope")
        oid,owner=r["Id"],r["OwnerId"]
        if any(not isinstance(v,str) or not v.strip() or v!=v.strip() for v in (oid,owner)) or oid in seen:
            raise ValueError("Missing or duplicate identity")
        seen.add(oid)
        if currency_field and r.get("CurrencyIsoCode")!=currency:
            raise ValueError("Unexpected currency")
        created=datetime.fromisoformat(r["CreatedDate"].replace("Z","+00:00"))
        if created.tzinfo is None or created.utcoffset() is None or created>finished:
            raise ValueError("Invalid or future creation timestamp")
        closed,won=r["IsClosed"],r["IsWon"]
        if type(closed) is not bool or type(won) is not bool or (won and not closed):
            raise ValueError("Inconsistent closure flags")
        raw=r["Amount"]
        if isinstance(raw,bool) or not isinstance(raw,(int,float,Decimal)):
            raise ValueError("Missing or invalid amount")
        value=Decimal(str(raw))
        if not value.is_finite() or not 0<=value<Decimal("1000000000000") or value!=value.quantize(Decimal(".01")):
            raise ValueError("Unsupported amount")
        typ=r["Type"]
        if typ is not None and not isinstance(typ,str):
            raise ValueError("Invalid opportunity type")
        rows.append({"opportunity_id":oid,"created_date_gst":created.astimezone(GST).date().isoformat(),
                     "owner_id":owner,"opportunity_type":(typ or "").strip() or "(Not set)",
                     "status":"won" if won else "lost" if closed else "open",
                     "amount_minor_units":int(value*100)})
    return rows

def capture(origin,key,secret,currency,*,single_currency_confirmed=False,transport=partial(request_json,parse_float=Decimal)):
    origin=validate_origin(origin)
    if currency not in CURRENCIES or not key.strip() or not secret.strip():
        raise ValueError("Credentials and supported currency required")
    started=datetime.now(timezone.utc)
    auth=transport(origin+"/services/oauth2/token",form={"grant_type":"client_credentials","client_id":key,"client_secret":secret})
    if (not isinstance(auth,dict) or not isinstance(auth.get("access_token"),str)
            or not auth["access_token"] or auth.get("instance_url")!=origin):
        raise SalesforceError("Invalid authentication or unexpected instance URL")
    token=auth["access_token"]
    meta=transport(origin+f"/services/data/{VERSION}/sobjects/Opportunity/describe",token=token)
    flags={k:meta.get(k) for k in ("createable","updateable","deletable")}
    if any(v is not False for v in flags.values()) or meta.get("queryable") is not True:
        raise SalesforceError("Opportunity read-only access could not be verified")
    names={f.get("name") for f in meta.get("fields",[]) if isinstance(f,dict)}
    if not set(REQUIRED)<=names:
        raise SalesforceError("Required creation fields unavailable")
    currency_field="CurrencyIsoCode" in names
    if not currency_field and not single_currency_confirmed:
        raise SalesforceError("Confirm single currency")
    fields=REQUIRED+(("CurrencyIsoCode",) if currency_field else ())
    records=query_all(origin,token,"SELECT "+", ".join(fields)+" FROM Opportunity WHERE Name LIKE 'SYN - %' ORDER BY Id",transport=transport)
    finished=datetime.now(timezone.utc)
    if started.astimezone(GST).date()!=finished.astimezone(GST).date():
        raise ValueError("Capture crossed reporting midnight")
    if not records:
        raise ValueError("No visible synthetic opportunities; no report exported")
    rows=normalize(records,finished,currency,currency_field)
    manifest={"schema_version":1,"source":"synthetic_salesforce_creation_snapshot","scope":SCOPE,
              "api_version":VERSION,"write_flags":flags,"currency":currency,
              "currency_source":"record_currency" if currency_field else "operator_confirmed_single_currency",
              "capture_start_utc":started.isoformat(),"capture_end_utc":finished.isoformat(),
              "reporting_date_gst":finished.astimezone(GST).date().isoformat(),"records":len(rows)}
    return rows,manifest

def analyze(rows,manifest):
    from datetime import date
    day=date.fromisoformat(manifest["reporting_date_gst"])
    monday=day-timedelta(days=day.weekday())
    if len(rows)!=manifest["records"] or len({r["opportunity_id"] for r in rows})!=len(rows):
        raise ValueError("Capture count or identity mismatch")
    for r in rows:
        if set(r)!=set(FIELDS) or r["status"] not in ("open","won","lost") or type(r["amount_minor_units"]) is not int or r["amount_minor_units"]<0:
            raise ValueError("Invalid normalized opportunity")
        if date.fromisoformat(r["created_date_gst"])>day:
            raise ValueError("Future cohort record")
    def agg(rs):
        return {"created_count":len(rs),"current_amount_minor_units":sum(r["amount_minor_units"] for r in rs),
                "open_count":sum(r["status"]=="open" for r in rs),
                "won_count":sum(r["status"]=="won" for r in rs),
                "lost_count":sum(r["status"]=="lost" for r in rs),
                "current_open_minor_units":sum(r["amount_minor_units"] for r in rs if r["status"]=="open")}
    def group(rs,field):
        return {v:agg([r for r in rs if r[field]==v]) for v in sorted({r[field] for r in rs})}
    def cohort(start,end):
        rs=[r for r in rows if start.isoformat()<=r["created_date_gst"]<=end.isoformat()]
        overall=agg(rs)
        owners=group(rs,"owner_id")
        types=group(rs,"opportunity_type")
        for gs in (owners,types):
            for k,v in overall.items():
                if sum(m[k] for m in gs.values())!=v:
                    raise ValueError("Cohort reconciliation failed")
        return {"start":start.isoformat(),"end":end.isoformat(),"metrics":overall,
                "by_owner":owners,"by_type":types,"evidence_ids":sorted(r["opportunity_id"] for r in rs)}
    previous=cohort(monday-timedelta(days=14),monday-timedelta(days=8))
    current=cohort(monday-timedelta(days=7),monday-timedelta(days=1))
    to_date=cohort(monday,day)
    return {"source":manifest["source"],"reporting_date_gst":day.isoformat(),"currency":manifest["currency"],
            "all_visible":agg(rows),"previous_week":previous,"last_complete_week":current,"current_week_to_date":to_date,
            "complete_week_delta":{k:current["metrics"][k]-previous["metrics"][k] for k in current["metrics"]},
            "limitations":["Visible synthetic opportunities with current creation timestamps only; deleted or inaccessible records are not included.",
                           "Creation cohorts include all statuses; amounts, owners, types and status are observed at capture, not creation.",
                           "Current amount of a creation cohort is not original pipeline created, booked revenue or event history.",
                           "Complete weeks are Monday–Sunday GST; current week-to-date is partial and not compared to a full week.",
                           "Capture is not atomic; coverage and source completeness are not independently established.",
                           "No CRM writes or employer data."]}

def render(report):
    cur=report["currency"]
    lines=["# Opportunity creation cohorts","",
           f"Synthetic Salesforce capture: {report['reporting_date_gst']} (GST) · {cur}",
           "Amounts are current at capture, not original creation values.","",
           "| Creation cohort | Created records | Current total amount | Still open | Current open amount | Won | Lost |",
           "|---|---:|---:|---:|---:|---:|---:|"]
    for label,k in (("Previous complete week","previous_week"),("Last complete week","last_complete_week"),("Current week to date","current_week_to_date")):
        c=report[k];m=c["metrics"]
        lines.append(f"| {label} ({c['start']} to {c['end']}) | {m['created_count']} | {money(m['current_amount_minor_units'],cur)} | {m['open_count']} | {money(m['current_open_minor_units'],cur)} | {m['won_count']} | {m['lost_count']} |")
    lines.extend(["",f"Complete-week creation count change: {report['complete_week_delta']['created_count']:+d}.",
                  f"All visible captured opportunities: {report['all_visible']['created_count']}.","","## Limitations",""]+["- "+x for x in report["limitations"]])
    return "\n".join(lines)+"\n"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--domain",required=True)
    p.add_argument("--currency",required=True,choices=sorted(CURRENCIES))
    p.add_argument("--confirm-single-currency",action="store_true")
    p.add_argument("--confirm-personal-dev-org",action="store_true")
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    if not args.confirm_personal_dev_org:
        p.error("Confirm isolated personal synthetic Developer Edition")
    try:
        if args.output.exists():
            raise ValueError("Output already exists")
        rows,m=capture(args.domain,getpass("Consumer Key: "),getpass("Consumer Secret: "),args.currency,
                       single_currency_confirmed=args.confirm_single_currency)
        report=analyze(rows,m)
        args.output.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".creation-",dir=args.output.parent) as temp:
            folder=Path(temp)/"capture"
            folder.mkdir()
            path=folder/"creation_cohort.csv"
            with path.open("w",newline="",encoding="utf-8") as f:
                writer=csv.DictWriter(f,fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            m["csv_sha256"]=hashlib.sha256(path.read_bytes()).hexdigest()
            (folder/"manifest.json").write_text(json.dumps(m,indent=2)+"\n",encoding="utf-8")
            (folder/"creation_report.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
            (folder/"creation_report.md").write_text(render(report),encoding="utf-8")
            folder.rename(args.output)
        print(render(report))
        print("Saved:",args.output.resolve())
        return 0
    except (SalesforceError,ValueError,TypeError,KeyError,AttributeError,OSError,ArithmeticError,csv.Error) as exc:
        print(str(exc) if isinstance(exc,SalesforceError) else "Creation capture failed: verify source fields, currency, dates and output directory.")
        return 1

if __name__=="__main__":
    raise SystemExit(main())
