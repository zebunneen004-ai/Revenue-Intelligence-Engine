"""Reconcile a Salesforce CLI JSON export against the deterministic enriched seed."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
from decimal import Decimal
import json
from pathlib import Path

from .salesforce_enriched_seed import generate

FIELDS = ("Name", "Amount", "StageName", "CloseDate", "Probability",
          "ForecastCategoryName", "Type", "NextStep")


def verify(export, as_of):
    _, manifest, expected = generate(as_of)
    result = export.get("result", {})
    rows = result.get("records")
    if (export.get("status") != 0 or result.get("done") is not True
            or not isinstance(rows, list) or result.get("totalSize") != len(rows)):
        raise ValueError("CLI export failed or is incomplete")
    by_name = {r["Name"]: r for r in rows}
    expected_names = {r["Name"] for r in expected}
    if len(by_name) != len(rows) or set(by_name) != expected_names:
        raise ValueError("Unexpected, missing or duplicate opportunity names")
    ids, account_ids = set(), {}
    counts = Counter()
    open_minor = weighted_minor = 0
    issues = []
    for exp in expected:
        row = by_name[exp["Name"]]
        name = exp["Name"]
        for f in FIELDS:
            if f not in row or row[f] != exp.get(f):
                issues.append(f"{name}: {f} differs")
        oid, aid = row.get("Id"), row.get("AccountId")
        if not isinstance(oid, str) or not oid or oid in ids:
            issues.append(f"{name}: missing or repeated opportunity ID")
        ids.add(oid)
        account = row.get("Account") or {}
        if account.get("Name") != exp["account_name"] or account.get("BillingCountry") != exp["market"]:
            issues.append(f"{name}: linked account or market differs")
        if not isinstance(aid, str) or not aid or account_ids.setdefault(exp["account_name"], aid) != aid:
            issues.append(f"{name}: inconsistent account ID")
        closed, won = row.get("IsClosed"), row.get("IsWon")
        if type(closed) is not bool or type(won) is not bool or (won and not closed):
            issues.append(f"{name}: invalid closure flags")
            continue
        status = "won" if won else "lost" if closed else "open"
        counts[status] += 1
        if status != exp["status"]:
            issues.append(f"{name}: status differs")
        if status == "open" and row.get("Amount") == exp["Amount"] and row.get("Probability") == exp["Probability"]:
            open_minor += exp["Amount"] * 100
            weighted_minor += exp["Amount"] * exp["Probability"]
    if len(account_ids) != manifest["accounts"] or len(set(account_ids.values())) != manifest["accounts"]:
        issues.append("Linked account count or identity differs")
    if (dict(counts) != manifest["status_counts"] or open_minor != manifest["open_pipeline_minor_units"]
            or weighted_minor != manifest["weighted_open_minor_units"]):
        issues.append("Financial or status totals differ")
    if issues:
        raise ValueError(f"{len(issues)} discrepancies:\n" + "\n".join(issues[:20]))
    return {"status": "PASS", "verified_opportunities": len(rows),
            "verified_linked_accounts": len(account_ids), "status_counts": dict(counts),
            "open_pipeline_minor_units": open_minor, "weighted_open_minor_units": weighted_minor,
            "open_by_forecast_category": manifest["open_by_forecast_category"],
            "open_missing_type": manifest["open_missing_type"],
            "open_missing_next_step": manifest["open_missing_next_step"],
            "open_past_due": manifest["open_past_due"],
            "note": "Enriched batch only; verifies returned fields and linked accounts, not organization-wide completeness or currency configuration."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--as-of", required=True, type=date.fromisoformat)
    p.add_argument("--input", required=True, type=Path)
    args = p.parse_args()
    try:
        result = verify(json.loads(args.input.read_text(encoding="utf-8-sig"), parse_float=Decimal), args.as_of)
        print(json.dumps(result, indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        print("Reconciliation failed:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
