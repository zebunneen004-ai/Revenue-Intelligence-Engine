"""Generate an auditable, offline management brief from a commercial snapshot."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re

from .salesforce_commercial import DETAIL_FIELDS, MARKETS
from .v2_pipeline import load_snapshot

GROUPS = {"market": "open_pipeline_by_market", "stage": "open_pipeline_by_stage",
          "forecast_category": "open_pipeline_by_forecast_category",
          "opportunity_type": "open_pipeline_by_opportunity_type",
          "owner_id": "open_pipeline_by_owner_id"}


def verified_bytes(folder, filename, manifest, key):
    path = folder / filename
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != manifest.get(key):
        raise ValueError("Snapshot hash mismatch: " + filename)
    return data


def load_commercial(folder):
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    verified_bytes(folder, "opportunities.csv", manifest, "csv_sha256")
    verified_bytes(folder, "commercial_details.csv", manifest, "commercial_details_sha256")
    summary = json.loads(verified_bytes(folder, "commercial_summary.json", manifest, "commercial_summary_sha256"))
    snap = load_snapshot(folder / "opportunities.csv", as_of=date.fromisoformat(manifest["as_of"]),
                         scope=manifest["scope"], currency=manifest["currency"])
    if snap.scope != "synthetic-opportunities-all-statuses":
        raise ValueError("Unsupported snapshot scope")
    seen, details = set(), []
    with (folder / "commercial_details.csv").open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        if tuple(reader.fieldnames or ()) != DETAIL_FIELDS:
            raise ValueError("Invalid commercial detail columns")
        for row in reader:
            oid = row["opportunity_id"]
            if oid in seen or oid not in snap.rows or None in row or any(v is None for v in row.values()):
                raise ValueError("Duplicate or unmatched commercial row")
            seen.add(oid)
            item = snap.rows[oid]
            if (row["status"] != item.status or row["currency"] != snap.currency
                    or row["amount_minor_units"] != str(item.cents)):
                raise ValueError("Commercial detail does not reconcile to normalized snapshot")
            if row["market"] not in MARKETS or any(not row[k].strip() for k in DETAIL_FIELDS):
                raise ValueError("Invalid commercial detail")
            row["close_date"] = date.fromisoformat(row["close_date"])
            row["amount_minor_units"] = item.cents
            details.append(row)
    if seen != set(snap.rows) or len(seen) != manifest["records"]:
        raise ValueError("Snapshot row count mismatch")
    counts = Counter(r["status"] for r in details)
    open_rows = [r for r in details if r["status"] == "open"]
    total = sum(r["amount_minor_units"] for r in open_rows)
    if (summary["currency"] != snap.currency or summary["status_counts"] !=
            {s: counts[s] for s in ("open", "won", "lost")} or
            total != summary["open_pipeline_minor_units"] or total != manifest["open_pipeline_minor_units"]):
        raise ValueError("Summary totals do not reconcile")
    for field, key in GROUPS.items():
        groups = {}
        for r in open_rows:
            g = groups.setdefault(r[field], {"open_deals": 0, "open_pipeline_minor_units": 0})
            g["open_deals"] += 1
            g["open_pipeline_minor_units"] += r["amount_minor_units"]
        if groups != summary[key]:
            raise ValueError("Breakdown does not reconcile: " + field)
    if sum(summary["accounts_by_market"].values()) != summary["accounts"]:
        raise ValueError("Account summary does not reconcile internally")
    return manifest, summary, details


def money(cents, currency):
    return f"{currency} {Decimal(cents) / 100:,.2f}"


def percent(n, d):
    return f"{Decimal(n) * 100 / d:.1f}%" if d else "N/A"


def report(manifest, summary, details):
    as_of = date.fromisoformat(manifest["as_of"])
    currency = manifest["currency"]
    opened = [r for r in details if r["status"] == "open"]
    counts = summary["status_counts"]
    total = summary["open_pipeline_minor_units"]
    overdue = [r for r in opened if r["close_date"] < as_of]
    near = [r for r in opened if 0 <= (r["close_date"] - as_of).days <= 60]
    missing = [r for r in opened if r["opportunity_type"] == "(Not set)"]
    markets = sorted(summary["open_pipeline_by_market"].items(),
                     key=lambda x: (-x[1]["open_pipeline_minor_units"], x[0]))
    top3 = sum(v["open_pipeline_minor_units"] for _, v in markets[:3])
    owners = summary["open_pipeline_by_owner_id"]
    categories = summary["open_pipeline_by_forecast_category"]
    lines = ["# Commercial management brief", "",
             f"Reporting date: {as_of.isoformat()} (GST) | Currency: {currency}",
             "Synthetic Salesforce Developer Edition data only.", "",
             "## Executive summary", "",
             f"- Open pipeline: {money(total, currency)} across {len(opened)} opportunities.",
             f"- Average open deal: {money(Decimal(total) / len(opened), currency) if opened else 'N/A'}.",
             f"- Closed-deal win rate: {percent(counts['won'], counts['won'] + counts['lost'])} ({counts['won']} won, {counts['lost']} lost; all captured records, not a period-specific rate).",
             f"- Top three markets hold {percent(top3, total)} of open pipeline.", "",
             "## Pipeline by market", "",
             "| Billing country | Open deals | Pipeline |", "|---|---:|---:|"]
    for market, g in markets:
        lines.append(f"| {market} | {g['open_deals']} | {money(g['open_pipeline_minor_units'], currency)} |")
    lines += ["", "## Review priorities", "",
              f"- {len(missing)} open deals have no opportunity type ({percent(len(missing), len(opened))}). Confirm classification before reporting new business.",
              f"- {len(overdue)} open deals have a close date before the snapshot date; value: {money(sum(r['amount_minor_units'] for r in overdue), currency)}. Review dates, not assumed losses.",
              f"- {len(near)} open deals are scheduled to close from today through day 60; value: {money(sum(r['amount_minor_units'] for r in near), currency)}. This is unweighted pipeline, not a revenue prediction.",
              f"- Open pipeline spans {len(owners)} owner ID(s) and {len(categories)} forecast category/categories. A single group limits comparative analysis.", "",
              "## Evidence and limitations", "",
              "- Three saved files checked against their manifest SHA-256 hashes; opportunity amounts, statuses and all five group totals reconciled.",
              "- Account totals are captured summary values and checked internally, not independently reconstructed from account records.",
              "- Hash checks detect changes relative to the manifest; they do not authenticate the source.",
              "- Billing country is not sales territory. No production data or inferred stage age is used.",
              "- A second distinct reporting date is required for period movement. No historical movement is claimed from same-day captures.",
              "- No LLM is used for calculations or narrative; this brief is deterministic.", ""]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot", type=Path)
    args = p.parse_args()
    try:
        manifest, summary, details = load_commercial(args.snapshot)
        brief = report(manifest, summary, details)
        out = args.snapshot / "management_brief.md"
        out.write_text(brief, encoding="utf-8")
        print(brief)
        print("Saved:", out)
        return 0
    except (ValueError, OSError, KeyError, TypeError, csv.Error, ArithmeticError):
        print("Report failed: missing, invalid or unreconciled snapshot files.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
