"""Read-only Lead preflight for the personal Salesforce Developer Edition."""
from __future__ import annotations

import argparse
from getpass import getpass
import json

from .salesforce_readonly import SalesforceError, validate_origin, request_json
from .salesforce_snapshot import VERSION, query_all

REQUIRED = ("Id","Company","CreatedDate","IsConverted","ConvertedOpportunityId",
            "Country","LeadSource","OwnerId")
FLAGS = ("createable","updateable","deletable")


def read_leads(origin, key, secret, *, transport=request_json):
    origin = validate_origin(origin)
    if not key.strip() or not secret.strip():
        raise ValueError("Both credentials are required")
    auth = transport(origin+"/services/oauth2/token", form={
        "grant_type":"client_credentials","client_id":key,"client_secret":secret})
    if (not isinstance(auth,dict) or not isinstance(auth.get("access_token"),str)
            or not auth["access_token"] or auth.get("instance_url")!=origin):
        raise SalesforceError("Invalid authentication or unexpected instance URL")
    token = auth["access_token"]
    meta = transport(origin+f"/services/data/{VERSION}/sobjects/Lead/describe",token=token)
    if not isinstance(meta,dict):
        raise SalesforceError("Invalid Lead metadata")
    flags = {k:meta.get(k) for k in FLAGS}
    names = {f.get("name") for f in meta.get("fields",[]) if isinstance(f,dict)}
    missing = sorted(set(REQUIRED)-names)
    result = {"object":"Lead","api_version":VERSION,"write_flags":flags,
              "queryable":meta.get("queryable"),"missing_fields":missing,
              "scope":"Company begins SYN - LEAD - ; personal Developer Edition only",
              "coverage":"Visible matching records only; compare with separately verified admin counts."}
    if any(v is not False for v in flags.values()):
        return {**result,"status":"BLOCKED_WRITE_PERMISSIONS"}, []
    if missing or meta.get("queryable") is not True:
        return {**result,"status":"BLOCKED_READ_OR_FIELDS"}, []
    soql = "SELECT "+", ".join(REQUIRED)+" FROM Lead WHERE Company LIKE 'SYN - LEAD - %' ORDER BY Id"
    records = query_all(origin,token,soql,transport=transport)
    seen=set()
    converted=linked=0
    for row in records:
        if not isinstance(row,dict) or not set(REQUIRED)<=row.keys():
            raise SalesforceError("Incomplete Lead record")
        if not isinstance(row["Company"],str) or not row["Company"].startswith("SYN - LEAD - "):
            raise SalesforceError("Non-synthetic Lead returned")
        lid=row["Id"]
        if not isinstance(lid,str) or not lid.strip() or lid in seen:
            raise SalesforceError("Invalid or duplicate Lead ID")
        seen.add(lid)
        if type(row["IsConverted"]) is not bool:
            raise SalesforceError("Invalid Lead conversion status")
        opp=row["ConvertedOpportunityId"]
        if opp is not None and (not isinstance(opp,str) or not opp.strip() or not row["IsConverted"]):
            raise SalesforceError("Invalid converted opportunity link")
        converted+=row["IsConverted"]
        linked+=opp is not None
    return {**result,"status":"READ_PREFLIGHT_PASS",
            "visible_synthetic_leads":len(records),
            "visible_converted_leads":converted,
            "visible_unconverted_leads":len(records)-converted,
            "visible_opportunity_linked_leads":linked,
            "conversion_rate_verified":False,
            "note":"No records written or saved. Zero visible leads is not evidence of a zero conversion rate."}, records


def check_leads(origin, key, secret, *, transport=request_json):
    result, _ = read_leads(origin, key, secret, transport=transport)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--domain",required=True)
    args=p.parse_args()
    try:
        origin=validate_origin(args.domain)
        result=check_leads(origin,getpass("Consumer Key: "),getpass("Consumer Secret: "))
        print(json.dumps(result,indent=2))
        return 0 if result["status"]=="READ_PREFLIGHT_PASS" else 1
    except (SalesforceError,ValueError,TypeError,KeyError,OSError) as exc:
        print(str(exc) if isinstance(exc,SalesforceError) else "Lead preflight failed; verify domain, credentials and response.")
        return 1


if __name__=="__main__":
    raise SystemExit(main())
