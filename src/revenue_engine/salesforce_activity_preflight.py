"""Metadata-only preflight for activity and creation-date capture in a personal dev org."""
from __future__ import annotations

import argparse
from getpass import getpass
import json
import re

from .salesforce_readonly import SalesforceError, request_json, validate_origin
from .salesforce_snapshot import VERSION

FLAGS=("createable","updateable","deletable")
OBJECTS={
    "Task":("Id","Subject","OwnerId","ActivityDate","CompletedDateTime","CreatedDate","Status","IsClosed","Type","TaskSubtype","WhatId","WhoId"),
    "Event":("Id","Subject","OwnerId","ActivityDate","StartDateTime","EndDateTime","CreatedDate","IsAllDayEvent","Type","WhatId","WhoId"),
    "Opportunity":("Id","Name","CreatedDate","OwnerId","Amount","IsClosed","IsWon","CloseDate","Type","StageName","ForecastCategoryName"),
}
CUSTOM=re.compile(r"^[A-Za-z][A-Za-z0-9_]*__c$")
CUES=re.compile(r"meeting|proposal|trial|attend|outcome|activity|show|result",re.I)

def inspect(origin,key,secret,*,transport=request_json):
    origin=validate_origin(origin)
    if not key.strip() or not secret.strip():
        raise ValueError("Both credentials are required")
    auth=transport(origin+"/services/oauth2/token",form={
        "grant_type":"client_credentials","client_id":key,"client_secret":secret})
    if (not isinstance(auth,dict) or not isinstance(auth.get("access_token"),str)
            or not auth["access_token"] or auth.get("instance_url")!=origin):
        raise SalesforceError("Invalid authentication or unexpected instance URL")
    token=auth["access_token"]
    results={}
    for obj,candidates in OBJECTS.items():
        try:
            meta=transport(origin+f"/services/data/{VERSION}/sobjects/{obj}/describe",token=token)
        except SalesforceError:
            results[obj]={"status":"DESCRIBE_UNAVAILABLE"}
            continue
        if not isinstance(meta,dict) or not isinstance(meta.get("fields"),list):
            results[obj]={"status":"INVALID_METADATA"}
            continue
        flags={k:meta.get(k) for k in FLAGS}
        if any(v is not False for v in flags.values()):
            results[obj]={"status":"BLOCKED_WRITE_PERMISSIONS","write_flags":flags}
            continue
        if meta.get("queryable") is not True:
            results[obj]={"status":"BLOCKED_QUERYABILITY","write_flags":flags}
            continue
        fields={}
        for f in meta["fields"]:
            if not isinstance(f,dict):
                continue
            name=f.get("name")
            if not isinstance(name,str):
                continue
            if name in candidates or (obj!="Opportunity" and CUSTOM.fullmatch(name) and CUES.search(name)):
                # No labels, picklist values, relationship targets or record data.
                fields[name]={"type":f.get("type"),"filterable":f.get("filterable"),
                              "nillable":f.get("nillable")}
        results[obj]={"status":"METADATA_VISIBLE","write_flags":flags,"queryable":True,
                      "candidate_fields":fields,"missing_standard_candidates":sorted(set(candidates)-fields.keys())}
    return {"status":"METADATA_PREFLIGHT_COMPLETE","api_version":VERSION,"objects":results,
            "limitations":["Metadata only; no object records queried or saved.",
                           "Metadata visibility does not establish successful field queries or source completeness.",
                           "Candidate fields do not establish business definitions, outcome semantics or activity links.",
                           "Object write flags checked per object; no record changes attempted."]}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--domain",required=True)
    p.add_argument("--confirm-personal-dev-org",action="store_true")
    a=p.parse_args()
    if not a.confirm_personal_dev_org:
        p.error("Confirm isolated personal synthetic Developer Edition only")
    try:
        origin=validate_origin(a.domain)
        result=inspect(origin,getpass("Consumer Key: "),getpass("Consumer Secret: "))
        print(json.dumps(result,indent=2))
        return 0
    except (SalesforceError,ValueError,TypeError,KeyError,OSError) as exc:
        print(str(exc) if isinstance(exc,SalesforceError) else "Metadata preflight failed; verify local credentials and domain.")
        return 1

if __name__=="__main__":
    raise SystemExit(main())
