"""Read-only Salesforce Developer Edition connectivity check.

Credentials are prompted locally, never persisted or printed. No CRM writes.
API version v65.0 is the version verified in the initial manual test.
"""
from __future__ import annotations

import argparse
from getpass import getpass
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler


class SalesforceError(RuntimeError):
    """Sanitized API error; response bodies are deliberately not logged."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validate_origin(value: str) -> str:
    """Restrict this initial connector to personal Developer Edition My Domains."""
    value = value.rstrip("/")
    p = urlsplit(value)
    if (p.scheme != "https" or p.netloc != p.hostname
            or p.path or p.query or p.fragment
            or not re.fullmatch(r"[a-z0-9-]+\.develop\.my\.salesforce\.com", p.hostname or "")):
        raise ValueError("Use an HTTPS Developer Edition My Domain, not a setup or Lightning URL")
    return value


def request_json(url, *, form=None, token=None, parse_float=float):
    headers = {"Accept": "application/json"}
    body = None
    if form is not None:
        body = urlencode(form).encode("ascii")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if token is not None:
        headers["Authorization"] = "Bearer " + token
    request = Request(url, data=body, headers=headers, method="POST" if body is not None else "GET")
    try:
        with build_opener(NoRedirect()).open(request, timeout=30) as response:
            return json.load(response, parse_float=parse_float)
    except HTTPError as exc:
        raise SalesforceError(f"Salesforce HTTP {exc.code}; check app, permissions and credentials") from None
    except (URLError, TimeoutError, ValueError, OSError):
        raise SalesforceError("Salesforce connection or response failed") from None


def check_connection(origin: str, key: str, secret: str, *, transport=request_json) -> dict:
    origin = validate_origin(origin)
    if not key.strip() or not secret.strip():
        raise ValueError("Both credentials are required")
    auth = transport(origin + "/services/oauth2/token", form={
        "grant_type": "client_credentials", "client_id": key, "client_secret": secret,
    })
    if not isinstance(auth, dict) or not isinstance(auth.get("access_token"), str) or not auth["access_token"]:
        raise SalesforceError("No access token returned")
    # The token endpoint can return an instance URL. Restrict this version to the
    # same validated Developer Edition host used for the token exchange.
    if auth.get("instance_url", "").rstrip("/") != origin:
        raise SalesforceError("Unexpected instance URL; refusing to forward token")
    token = auth["access_token"]
    api = origin + "/services/data/v65.0"
    result = {}
    queries = {
        "Account": "SELECT Id, Name, Industry, Type, BillingCountry, OwnerId FROM Account WHERE Name LIKE 'SYN - %' LIMIT 1",
        "Opportunity": "SELECT Id, AccountId, Name, Amount, StageName, CloseDate, IsClosed, IsWon, Type, ForecastCategoryName, Probability, OwnerId FROM Opportunity WHERE Name LIKE 'SYN - %' LIMIT 1",
    }
    for obj, soql in queries.items():
        meta = transport(api + "/sobjects/" + obj + "/describe", token=token)
        flags = {name: meta.get(name) for name in ("createable", "updateable", "deletable")}
        if any(v is not False for v in flags.values()):
            raise SalesforceError(f"{obj}: write permissions present or could not be verified")
        q = transport(api + "/query?" + urlencode({"q": soql}), token=token)
        records = q.get("records")
        if not isinstance(records, list):
            raise SalesforceError(f"{obj}: malformed query response")
        result[obj] = {"synthetic_sample_records": len(records), **flags}
        if obj == "Opportunity" and records:
            rec = records[0]
            result[obj]["sample_amount"] = rec.get("Amount")
            result[obj]["sample_stage"] = rec.get("StageName")
            result[obj]["sample_close_date"] = rec.get("CloseDate")
    result["status"] = ("PASS" if all(result[obj]["synthetic_sample_records"] > 0
                                   for obj in queries) else "NO_VISIBLE_SYNTHETIC_RECORDS")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--domain", required=True, help="Developer Edition My Domain HTTPS origin")
    args = p.parse_args()
    try:
        origin = validate_origin(args.domain)
        key = getpass("Consumer Key: ")
        secret = getpass("Consumer Secret: ")
        result = check_connection(origin, key, secret)
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "PASS" else 1
    except (SalesforceError, ValueError) as exc:
        print(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
