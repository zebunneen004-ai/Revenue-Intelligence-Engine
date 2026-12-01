"""Export a synthetic, read-only Salesforce opportunity snapshot to local build/."""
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
import re
from urllib.parse import urlencode

from .salesforce_readonly import SalesforceError, validate_origin, request_json
from .v2_pipeline import FIELDS, make_snapshot

VERSION = "v65.0"
SCOPE = "synthetic-opportunities-all-statuses"
PREFIX = "SYN - "
GST = timezone(timedelta(hours=4))
CURRENCIES = {"AED", "USD", "EUR", "GBP"}
QUERY_FIELDS = ("Id", "Name", "Amount", "IsClosed", "IsWon", "StageName",
                "CloseDate", "AccountId", "OwnerId", "Type", "ForecastCategoryName")


def query_all(origin, token, soql, *, transport):
    path = f"/services/data/{VERSION}/query"
    url = origin + path + "?" + urlencode({"q": soql})
    rows, seen = [], set()
    total = None
    while True:
        page = transport(url, token=token)
        if not isinstance(page, dict) or type(page.get("done")) is not bool or not isinstance(page.get("records"), list):
            raise SalesforceError("Invalid query page")
        if total is None:
            total = page.get("totalSize")
            if type(total) is not int or total < 0:
                raise SalesforceError("Invalid query total")
        rows.extend(page["records"])
        if len(rows) > total:
            raise SalesforceError("Query exceeded declared total")
        if page["done"]:
            if len(rows) != total:
                raise SalesforceError("Incomplete query results")
            return rows
        locator = page.get("nextRecordsUrl")
        if (not isinstance(locator, str)
                or not re.fullmatch(re.escape(path) + r"/[A-Za-z0-9_-]+", locator)
                or locator in seen):
            raise SalesforceError("Invalid or repeated query locator")
        seen.add(locator)
        url = origin + locator


def capture(origin, key, secret, currency, *, single_currency_confirmed=False,
            transport=partial(request_json, parse_float=Decimal), include_commercial=False, include_advanced=False):
    if include_advanced and not include_commercial:
        raise ValueError("Advanced capture requires commercial capture")
    origin = validate_origin(origin)
    if currency not in CURRENCIES:
        raise ValueError("Unsupported currency")
    if not key.strip() or not secret.strip():
        raise ValueError("Both credentials are required")
    started = datetime.now(timezone.utc)
    auth = transport(origin + "/services/oauth2/token", form={
        "grant_type": "client_credentials", "client_id": key, "client_secret": secret})
    if (not isinstance(auth, dict) or not isinstance(auth.get("access_token"), str)
            or not auth["access_token"] or auth.get("instance_url", "").rstrip("/") != origin):
        raise SalesforceError("Invalid authentication response or unexpected instance URL")
    token = auth["access_token"]
    api = origin + f"/services/data/{VERSION}"
    meta = transport(api + "/sobjects/Opportunity/describe", token=token)
    if any(meta.get(k) is not False for k in ("createable", "updateable", "deletable")):
        raise SalesforceError("Opportunity write permissions present or unverified")
    names = {f.get("name") for f in meta.get("fields", [])}
    requested = QUERY_FIELDS + (("Probability", "NextStep") if include_advanced else ())
    if not set(requested) <= names:
        raise SalesforceError("Required Opportunity fields unavailable")
    currency_field = "CurrencyIsoCode" in names
    if not currency_field and not single_currency_confirmed:
        raise SalesforceError("Confirm organization single currency before export")
    fields = requested + (("CurrencyIsoCode",) if currency_field else ())
    soql = "SELECT " + ", ".join(fields) + " FROM Opportunity WHERE Name LIKE 'SYN - %' ORDER BY Id"
    records = query_all(origin, token, soql, transport=transport)
    accounts = None
    if include_commercial:
        account_meta = transport(api + "/sobjects/Account/describe", token=token)
        if any(account_meta.get(k) is not False for k in ("createable", "updateable", "deletable")):
            raise SalesforceError("Account write permissions present or unverified")
        accounts = query_all(origin, token,
            "SELECT Id, Name, BillingCountry FROM Account WHERE Name LIKE 'SYN - %' ORDER BY Id",
            transport=transport)
    finished = datetime.now(timezone.utc)
    if not records:
        raise SalesforceError("No visible synthetic opportunities; no snapshot exported")
    rows = []
    for rec in records:
        if not isinstance(rec, dict) or not set(fields) <= rec.keys():
            raise SalesforceError("Incomplete Opportunity record")
        if not isinstance(rec["Name"], str) or not rec["Name"].startswith(PREFIX):
            raise SalesforceError("Non-synthetic record returned")
        if currency_field and rec["CurrencyIsoCode"] != currency:
            raise SalesforceError("Unexpected record currency; no automatic conversion")
        closed, won = rec["IsClosed"], rec["IsWon"]
        if type(closed) is not bool or type(won) is not bool or (won and not closed):
            raise SalesforceError("Inconsistent closure flags")
        raw = rec["Amount"]
        if isinstance(raw, bool) or not isinstance(raw, (int, float, Decimal)):
            raise SalesforceError("Missing or invalid amount")
        amount = Decimal(str(raw))
        if not amount.is_finite() or amount < 0 or amount >= Decimal("1000000000000") or amount != amount.quantize(Decimal("0.01")):
            raise SalesforceError("Amount outside supported two-decimal contract")
        rows.append({"opportunity_id": rec["Id"],
                     "status": "won" if won else "lost" if closed else "open",
                     "amount": f"{amount:.2f}", "currency": currency})
    as_of = finished.astimezone(GST).date()
    if started.astimezone(GST).date() != as_of:
        raise SalesforceError("Capture crossed reporting midnight; rerun")
    snap = make_snapshot(rows, as_of=as_of, scope=SCOPE, currency=currency)
    manifest = {"as_of": as_of.isoformat(), "capture_start_utc": started.isoformat(),
                "capture_end_utc": finished.isoformat(), "scope": SCOPE,
                "currency": currency, "currency_source": "record_currency" if currency_field else "operator_confirmed_single_currency",
                "records": len(rows), "open_pipeline_minor_units": sum(v.cents for v in snap.rows.values() if v.status == "open"),
                "coverage": "All matching visible records returned by query; not proof of org-wide completeness",
                "api_version": VERSION}
    if include_commercial:
        from .salesforce_commercial import enrich
        details, summary = enrich(records, accounts, snap)
        if include_advanced:
            from .advanced_commercial import extract_fields
            return rows, manifest, details, summary, extract_fields(records)
        return rows, manifest, details, summary
    return rows, manifest


def save_snapshot(rows, manifest, *, root=Path("build") / "salesforce_snapshots", commercial=None, advanced=None):
    if advanced is not None and commercial is None:
        raise ValueError("Advanced data requires commercial data")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out = root / stamp
    out.mkdir(parents=True, exist_ok=False)
    path = out / "opportunities.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    manifest = dict(manifest, csv_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    if commercial is not None:
        from .salesforce_commercial import DETAIL_FIELDS
        details, summary = commercial
        detail_path = out / "commercial_details.csv"
        with detail_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=DETAIL_FIELDS)
            writer.writeheader()
            writer.writerows(details)
        summary_path = out / "commercial_summary.json"
        summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        manifest.update(commercial_details_sha256=hashlib.sha256(detail_path.read_bytes()).hexdigest(),
                        commercial_summary_sha256=hashlib.sha256(summary_path.read_bytes()).hexdigest())
    if advanced is not None:
        advanced_path = out / "advanced_fields.json"
        advanced_path.write_text(json.dumps(advanced, indent=2) + "\n", encoding="utf-8")
        manifest["advanced_fields_sha256"] = hashlib.sha256(advanced_path.read_bytes()).hexdigest()
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--domain", required=True)
    p.add_argument("--currency", required=True, choices=sorted(CURRENCIES))
    p.add_argument("--confirm-single-currency", action="store_true")
    p.add_argument("--commercial", action="store_true", help="Include linked synthetic accounts and reconciled breakdowns")
    args = p.parse_args()
    try:
        origin = validate_origin(args.domain)
        result = capture(origin, getpass("Consumer Key: "), getpass("Consumer Secret: "),
                         args.currency, single_currency_confirmed=args.confirm_single_currency,
                         include_commercial=args.commercial)
        rows, manifest = result[:2]
        commercial = result[2:] if args.commercial else None
        out = save_snapshot(rows, manifest, commercial=commercial)
        print(json.dumps({"status": "PASS", "output": str(out), **manifest,
                          **({"commercial": commercial[1]} if commercial else {})}, indent=2))
        return 0
    except (SalesforceError, ValueError, OSError):
        print("Snapshot export failed. Check credentials, field permissions, currency and local output access.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
