"""Exact, evidence-backed open-pipeline movement reconciliation for V2.

The normalized input contract requires one row per opportunity and reporting
snapshot, with explicit open/won/lost status. Absence is never treated as a loss.
Amounts are integer minor units internally, in a single declared currency.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Iterable, Mapping

FIELDS = ("opportunity_id", "status", "amount", "currency")
STATUSES = {"open", "won", "lost"}
CATEGORIES = (
    "newly_observed_open", "reopened", "closed_won", "closed_lost",
    "missing_from_current", "amount_increase", "amount_decrease",
)


@dataclass(frozen=True)
class Opportunity:
    status: str
    cents: int


@dataclass(frozen=True)
class Snapshot:
    as_of: date
    scope: str
    currency: str
    rows: Mapping[str, Opportunity]


def _cents(value: str) -> int:
    # Reject signs, ambiguous thousands separators, NaN and silent rounding.
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,2})?", value):
        raise ValueError(f"Invalid nonnegative monetary amount: {value!r}")
    whole, _, fraction = value.partition(".")
    return int(whole) * 100 + int(fraction.ljust(2, "0"))


def make_snapshot(rows: Iterable[Mapping[str, str]], *, as_of: date,
                  scope: str, currency: str) -> Snapshot:
    if type(as_of) is not date:
        raise ValueError("An explicit snapshot date is required")
    if not scope.strip():
        raise ValueError("An explicit report scope is required")
    if not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("Use a three-letter currency code with two decimal minor units")
    # Initial contract supports these two-decimal currencies only.
    if currency not in {"AED", "USD", "EUR", "GBP"}:
        raise ValueError("Currency is not supported by the two-decimal input contract")
    parsed = {}
    for row in rows:
        if set(row) != set(FIELDS) or any(not isinstance(row[k], str) for k in FIELDS):
            raise ValueError("Each row must have exactly the normalized fields")
        oid = row["opportunity_id"]
        if not oid or oid != oid.strip():
            raise ValueError("Missing or unnormalized opportunity ID")
        if oid in parsed:
            raise ValueError(f"Duplicate opportunity ID: {oid}")
        if row["status"] not in STATUSES:
            raise ValueError(f"Unmapped status for {oid}")
        if row["currency"] != currency:
            raise ValueError(f"Currency mismatch for {oid}")
        parsed[oid] = Opportunity(row["status"], _cents(row["amount"]))
    return Snapshot(as_of, scope, currency, parsed)


def load_snapshot(path: Path, *, as_of: date, scope: str, currency: str) -> Snapshot:
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        if reader.fieldnames is None or len(reader.fieldnames) != len(FIELDS) or set(reader.fieldnames) != set(FIELDS):
            raise ValueError("CSV must contain exactly the four normalized columns")
        return make_snapshot(reader, as_of=as_of, scope=scope, currency=currency)


def reconcile(previous: Snapshot, current: Snapshot) -> dict:
    if current.as_of <= previous.as_of:
        raise ValueError("Current snapshot must be strictly later")
    if previous.scope != current.scope or previous.currency != current.currency:
        raise ValueError("Snapshot scope and currency must match")

    totals = dict.fromkeys(CATEGORIES, 0)
    evidence = []
    for oid in sorted(previous.rows.keys() | current.rows.keys()):
        a, b = previous.rows.get(oid), current.rows.get(oid)
        before = a.cents if a and a.status == "open" else 0
        after = b.cents if b and b.status == "open" else 0
        was_open = a is not None and a.status == "open"
        is_open = b is not None and b.status == "open"
        if was_open and is_open:
            if before == after:
                continue
            category = "amount_increase" if after > before else "amount_decrease"
        elif is_open:
            category = "newly_observed_open" if a is None else "reopened"
        elif was_open:
            category = "missing_from_current" if b is None else "closed_" + b.status
        else:
            continue
        delta = after - before
        totals[category] += delta
        evidence.append({
            "opportunity_id": oid,
            "previous_status": a.status if a else None,
            "current_status": b.status if b else None,
            "opening_cents": before,
            "closing_cents": after,
            "movement": category,
            "delta_cents": delta,
        })

    opening = sum(v.cents for v in previous.rows.values() if v.status == "open")
    closing = sum(v.cents for v in current.rows.values() if v.status == "open")
    if opening + sum(totals.values()) != closing:
        raise RuntimeError("Pipeline movement did not reconcile")
    missing = sum(x["movement"] == "missing_from_current" for x in evidence)
    return {
        "previous_date": previous.as_of.isoformat(),
        "current_date": current.as_of.isoformat(),
        "scope": current.scope,
        "currency": current.currency,
        "unit": "minor_units_1_100",
        "opening_pipeline_cents": opening,
        "closing_pipeline_cents": closing,
        "net_change_cents": closing - opening,
        "movement_cents": totals,
        "evidence": evidence,
        "unresolved_missing_count": missing,
        "warnings": [
            "Scope and completeness are operator declarations, not independently verified.",
            "Newly observed does not prove newly created; disappearance does not prove closure.",
        ] + (["Investigate missing IDs before distributing the report."] if missing else []),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path)
    p.add_argument("current", type=Path)
    p.add_argument("--previous-date", type=date.fromisoformat, required=True)
    p.add_argument("--current-date", type=date.fromisoformat, required=True)
    p.add_argument("--scope", required=True, help="Declare matching snapshot filters/population")
    p.add_argument("--currency", required=True)
    args = p.parse_args()
    a = load_snapshot(args.previous, as_of=args.previous_date, scope=args.scope, currency=args.currency)
    b = load_snapshot(args.current, as_of=args.current_date, scope=args.scope, currency=args.currency)
    print(json.dumps(reconcile(a, b), indent=2))


if __name__ == "__main__":
    main()
