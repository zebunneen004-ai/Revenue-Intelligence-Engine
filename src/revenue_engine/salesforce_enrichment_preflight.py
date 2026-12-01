"""Preflight enriched synthetic opportunity fields using the read-only integration."""
from __future__ import annotations

import argparse
from getpass import getpass
import json
from urllib.parse import urlencode

from .salesforce_readonly import SalesforceError, validate_origin, request_json
from .salesforce_snapshot import VERSION

FIELDS = ("Id", "Name", "Type", "ForecastCategoryName", "Probability", "NextStep", "OwnerId")
TEST_NAME = "SYN - V2 Enrichment Test 01"


def preflight(origin, key, secret, *, transport=request_json):
    origin = validate_origin(origin)
    if not key.strip() or not secret.strip():
        raise ValueError("Both credentials are required")
    auth = transport(origin + "/services/oauth2/token", form={
        "grant_type": "client_credentials", "client_id": key, "client_secret": secret})
    if (not isinstance(auth, dict) or not isinstance(auth.get("access_token"), str)
            or not auth["access_token"] or auth.get("instance_url", "").rstrip("/") != origin):
        raise SalesforceError("Unexpected authentication response")
    token = auth["access_token"]
    api = origin + "/services/data/" + VERSION
    meta = transport(api + "/sobjects/Opportunity/describe", token=token)
    flags = {k: meta.get(k) for k in ("createable", "updateable", "deletable")}
    if any(v is not False for v in flags.values()):
        raise SalesforceError("Opportunity write access present or unverified")
    names = {f.get("name") for f in meta.get("fields", [])}
    missing = sorted(set(FIELDS) - names)
    if missing:
        raise SalesforceError("Missing readable fields: " + ", ".join(missing))
    q = "SELECT " + ", ".join(FIELDS) + " FROM Opportunity WHERE Name = '" + TEST_NAME + "'"
    response = transport(api + "/query?" + urlencode({"q": q}), token=token)
    records = response.get("records")
    if (not isinstance(records, list) or len(records) != 1
            or response.get("totalSize") != 1 or response.get("done") is not True):
        raise SalesforceError("Expected exactly one visible enrichment test opportunity")
    row = records[0]
    if not isinstance(row, dict) or not set(FIELDS) <= row.keys() or row["Name"] != TEST_NAME:
        raise SalesforceError("Incomplete or unexpected enrichment test record")
    if (row["Type"] != "New Customer" or row["ForecastCategoryName"] != "Commit"
            or row["Probability"] != 90 or row["NextStep"] != "Confirm contract approval"
            or not isinstance(row["OwnerId"], str) or not row["OwnerId"].strip()):
        raise SalesforceError("Enrichment test values do not match expected values")
    return {"status": "PASS", "opportunity_write_permissions": flags,
            "readable_fields": list(FIELDS), "matched_test_records": 1,
            "type": row["Type"], "forecast_category": row["ForecastCategoryName"],
            "probability": row["Probability"], "next_step_matches": True,
            "owner_id_present": True}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--domain", required=True)
    args = p.parse_args()
    try:
        result = preflight(args.domain, getpass("Consumer Key: "), getpass("Consumer Secret: "))
        print(json.dumps(result, indent=2))
        return 0
    except (SalesforceError, ValueError) as exc:
        print("Preflight failed:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
