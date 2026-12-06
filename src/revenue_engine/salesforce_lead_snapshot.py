"""Capture and reconcile the isolated synthetic Salesforce Lead experiment."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from getpass import getpass
import io
import json
from pathlib import Path
import tempfile

from .lead_analytics import FIELDS, load_leads, analyze
from .salesforce_lead_preflight import read_leads
from .salesforce_readonly import SalesforceError, request_json, validate_origin
from .salesforce_snapshot import GST

# Expected experimental design, independently verified by the operator's
# admin queries and conversion transaction. Not used to calculate actual rates.
COUNTRIES = ("Bahrain","Kuwait","Oman","Qatar","Saudi Arabia","United Arab Emirates")
CONVERTED = (5,7,4,8,12,9)
LINKED = (3,5,2,6,8,6)
SCOPE = "synthetic-lead-conversion-experiment-v1"


def normalize(records):
    rows = []
    for rec in records:
        for key in ("Id","CreatedDate","OwnerId"):
            if not isinstance(rec[key],str) or not rec[key].strip() or rec[key]!=rec[key].strip():
                raise ValueError("Missing or invalid required Lead field")
        for key in ("Country","LeadSource"):
            if rec[key] is not None and not isinstance(rec[key],str):
                raise ValueError("Invalid optional Lead field")
        rows.append({"lead_id":rec["Id"],"created_at":rec["CreatedDate"],
                     "is_converted":str(rec["IsConverted"]).lower(),
                     "converted_opportunity_id":rec["ConvertedOpportunityId"] or "",
                     "country":rec["Country"] or "","lead_source":rec["LeadSource"] or "",
                     "owner_id":rec["OwnerId"]})
    return rows


def verify_seed(records):
    expected = {}
    for m,country in enumerate(COUNTRIES):
        for i in range(1,21):
            expected[f"SYN - LEAD - {m+1}-{i:02}"] = (
                country,i<=CONVERTED[m],i<=LINKED[m])
    actual = {}
    links = set()
    for rec in records:
        name = rec["Company"]
        if name in actual:
            raise ValueError("Duplicate synthetic company")
        opp = rec["ConvertedOpportunityId"]
        actual[name] = (rec["Country"],rec["IsConverted"],opp is not None)
        if opp is not None:
            if opp in links:
                raise ValueError("Unexpected shared synthetic opportunity link")
            links.add(opp)
    if actual != expected:
        raise ValueError("Lead experiment differs from independently verified seed design")


def capture(origin, key, secret, *, root=Path("build/lead_snapshots"), transport=request_json):
    started = datetime.now(timezone.utc)
    preflight,records = read_leads(origin,key,secret,transport=transport)
    finished = datetime.now(timezone.utc)
    if preflight["status"] != "READ_PREFLIGHT_PASS":
        raise SalesforceError("Lead capture blocked by permissions or fields")
    if started.astimezone(GST).date()!=finished.astimezone(GST).date():
        raise ValueError("Capture crossed GST midnight")
    verify_seed(records)
    rows=normalize(records)
    root=Path(root)
    root.mkdir(parents=True,exist_ok=True)
    stamp=finished.strftime("%Y%m%dT%H%M%S%fZ")
    out=root/stamp
    if out.exists():
        raise FileExistsError("Capture already exists")
    # Keep incomplete captures out of the published snapshot directory.
    with tempfile.TemporaryDirectory(prefix=".lead-",dir=root) as temp:
        folder=Path(temp)/"snapshot"
        folder.mkdir()
        path=folder/"leads.csv"
        with path.open("w",encoding="utf-8",newline="") as handle:
            writer=csv.DictWriter(handle,fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        normalized,digest=load_leads(path,finished)
        summary=analyze(normalized,finished)
        m=summary["metrics"]
        if (m["leads"],m["converted_leads"],m["leads_linked_to_opportunity"],m["distinct_linked_opportunity_ids"])!=(120,45,30,30):
            raise ValueError("Lead counts failed reconciliation")
        for country,converted,linked in zip(COUNTRIES,CONVERTED,LINKED):
            g=summary["breakdowns"]["country"][country]
            if (g["leads"],g["converted_leads"],g["leads_linked_to_opportunity"])!=(20,converted,linked):
                raise ValueError("Country counts failed reconciliation")
        manifest={"schema_version":1,"scope":SCOPE,"source":"synthetic_salesforce_lead_snapshot",
                  "capture_start_utc":started.isoformat(),"capture_end_utc":finished.isoformat(),
                  "reporting_date_gst":finished.astimezone(GST).date().isoformat(),
                  "api_version":preflight["api_version"],"write_flags":preflight["write_flags"],
                  "csv_sha256":digest,"metrics":m,"seed_design_reconciled":True,
                  "limitations":["Verified against this fixed synthetic experiment only.",
                    "Coverage is not proof of org-wide completeness.",
                    "Capture is not an atomic CRM snapshot. No credentials stored."]}
        (folder/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
        folder.rename(out)
    return out,manifest,summary


def load_snapshot(folder):
    folder=Path(folder)
    m=json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    if (m.get("schema_version")!=1 or m.get("scope")!=SCOPE
            or m.get("source")!="synthetic_salesforce_lead_snapshot"
            or m.get("seed_design_reconciled") is not True
            or m.get("write_flags")!={"createable":False,"updateable":False,"deletable":False}):
        raise ValueError("Unexpected Lead snapshot manifest")
    finished=datetime.fromisoformat(m["capture_end_utc"])
    rows,digest=load_leads(folder/"leads.csv",finished)
    if digest!=m["csv_sha256"]:
        raise ValueError("Lead snapshot hash mismatch")
    summary=analyze(rows,finished)
    if summary["metrics"]!=m["metrics"] or summary["reporting_date_gst"]!=m["reporting_date_gst"]:
        raise ValueError("Lead snapshot summary mismatch")
    return rows,finished,m


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--domain",required=True)
    args=p.parse_args()
    try:
        origin=validate_origin(args.domain)
        out,m,summary=capture(origin,getpass("Consumer Key: "),getpass("Consumer Secret: "))
        print(json.dumps({"status":"SEED_RECONCILIATION_PASS","output":str(out),
                          **m,"by_country":summary["breakdowns"]["country"]},indent=2))
        return 0
    except (SalesforceError,ValueError,TypeError,KeyError,OSError,csv.Error,ArithmeticError) as exc:
        print(str(exc) if isinstance(exc,SalesforceError) else "Lead capture failed: permissions, seed coverage, source fields, integrity or local output.")
        return 1


if __name__=="__main__":
    raise SystemExit(main())
