"""Attribute changes in CRM-weighted open value between two synthetic captures.

Bridge calculations stay in Python. Amounts use integer minor units and probabilities
use millionths of a percent. The factor of two retains exact interaction halves.
"""
from collections import defaultdict
from datetime import date
from decimal import Decimal
import json

from .advanced_commercial import probability
from .commercial_brief import load_commercial, verified_bytes
from .commercial_risk import assess
from .leadership_brief import compare

SCALE = 100_000_000
TICKS = 2 * SCALE
DRIVERS = {
    "first": "Newly observed",
    "reopen": "Reopened",
    "in": "Transfers in",
    "size": "Deal size",
    "rate": "CRM probability",
    "won": "Closed won",
    "lost": "Closed lost",
    "out": "Transfers out",
    "missing": "No longer visible",
}
ALL = ("portfolio", "All markets")


def rounded(ticks):
    """Round half away from zero once per displayed amount."""
    if ticks is None:
        return None
    return (1 if ticks >= 0 else -1) * ((abs(ticks) + SCALE) // TICKS)


def rate(value):
    p = probability(value)
    if p is None:
        return None
    if p.as_tuple().exponent < -6:
        raise ValueError("At most six decimal places supported for CRM percentages")
    return int(p * 1_000_000)


def attribute(before, after):
    """Symmetric amount and probability effects for a continuously open deal."""
    a, b = before["amount"], after["amount"]
    p, q = before["rate"], after["rate"]
    return {"size": (b - a) * (p + q), "rate": (q - p) * (a + b)}


def read_capture(folder):
    manifest, summary, rows = load_commercial(folder)
    raw = verified_bytes(folder, "advanced_fields.json", manifest, "advanced_fields_sha256")
    return manifest, summary, rows, json.loads(raw, parse_float=Decimal)


def due_without_step(row, info, as_of):
    """Include today through day 30 across all open forecast categories."""
    return (row["status"] == "open" and not info["next_step_present"]
            and 0 <= (row["close_date"] - as_of).days <= 30)


def endpoint(capture):
    m, _, rows, advanced = capture
    as_of = date.fromisoformat(m["as_of"])
    risk = assess(*capture)
    high = set(risk["priority_breakdown"]["high"]["opportunity_ids"])
    deals = {}
    for r in rows:
        oid = r["opportunity_id"]
        info = advanced[oid]
        deals[oid] = {
            "market": r["market"], "owner": r["owner_id"], "status": r["status"],
            "amount": r["amount_minor_units"], "rate": rate(info["probability"]),
            "close": r["close_date"].isoformat(), "category": r["forecast_category"],
            "due_without_step": due_without_step(r, info, as_of),
            "next": info["next_step_present"], "high": oid in high,
        }
    return deals, risk["open"]


def scopes(deal):
    if not deal or deal["status"] != "open":
        return set()
    return {ALL, ("market", deal["market"]), ("owner", deal["owner"])}


def boundary(prior, current, inside_before):
    if inside_before:
        if current is None:
            return "missing"
        return "out" if current["status"] == "open" else current["status"]
    if prior is None:
        return "first"
    return "in" if prior["status"] == "open" else "reopen"


def summarize(records, key, ids):
    rows = []
    endpoints = [{"count": 0, "open": 0, "covered": 0, "ticks": 0} for _ in range(2)]
    high = {"amount": 0, "count": 0}
    totals = dict.fromkeys(DRIVERS, 0)
    counts = dict.fromkeys(DRIVERS, 0)
    for oid in ids:
        pair = records[oid]
        inside = [key in scopes(d) for d in pair]
        values = [0, 0]
        for i, d in enumerate(pair):
            if not inside[i]:
                continue
            e = endpoints[i]
            e["count"] += 1
            e["open"] += d["amount"]
            if d["rate"] is None:
                values[i] = None
            else:
                values[i] = 2 * d["amount"] * d["rate"]
                e["covered"] += 1
                e["ticks"] += values[i]
        if inside[1] and pair[1]["high"]:
            high["amount"] += pair[1]["amount"]
            high["count"] += 1
        effects = {}
        if None not in values:
            delta = values[1] - values[0]
            if all(inside):
                effects = {k: v for k, v in attribute(*pair).items() if v}
            else:
                effects = {boundary(*pair, inside[0]): delta}
            if sum(effects.values()) != delta:
                raise ValueError("Deal attribution does not balance")
            for k, v in effects.items():
                totals[k] += v
                counts[k] += 1
        rows.append({"id": oid, "inside": inside, "effects": effects if None not in values else None})

    a, b = endpoints
    for e in endpoints:
        if e["covered"] != e["count"]:
            e["ticks"] = None
        e["weighted"] = rounded(e["ticks"])
    drivers = None
    split = None
    delta = adjustment = None
    if a["ticks"] is not None and b["ticks"] is not None:
        if a["ticks"] + sum(totals.values()) != b["ticks"]:
            raise ValueError("Scope attribution does not balance")
        drivers = [{"key": k, "label": DRIVERS[k], "count": counts[k],
                    "ticks": v, "amount": rounded(v)}
                   for k, v in totals.items() if counts[k]]
        delta = b["weighted"] - a["weighted"]
        adjustment = delta - sum(d["amount"] for d in drivers)
        # Wins remove opening weighted value. Never infer proceeds from that exit.
        won = rounded(totals["won"])
        other = rounded(sum(totals.values()) - totals["won"])
        split = {"won": won, "other": other, "rounding": delta - won - other}
    return {"kind": key[0], "name": key[1], "start": a, "end": b,
            "open_delta": b["open"] - a["open"], "weighted_delta": delta,
            "rounding": adjustment, "drivers": drivers, "exit_split": split, "high": high, "rows": rows}


def build(previous, current):
    """Reconcile against existing portfolio and risk calculations at both endpoints."""
    movement = compare(previous[:3], current[:3], source="synthetic")["movement"]
    old, initial = endpoint(previous)
    new, final = endpoint(current)
    records = {}
    groups = defaultdict(list)
    groups[ALL] = []
    for oid in sorted(old.keys() | new.keys()):
        pair = [old.get(oid), new.get(oid)]
        keys = scopes(pair[0]) | scopes(pair[1])
        if keys:
            records[oid] = pair
            for key in keys:
                groups[key].append(oid)
    views = [summarize(records, k, groups[k]) for k in [ALL, *sorted(set(groups) - {ALL})]]
    portfolio = views[0]
    for side, ref in (("start", initial), ("end", final)):
        e = portfolio[side]
        if (e["open"], e["count"], e["weighted"]) != (
                ref["amount_minor_units"], ref["count"], ref["weighted_minor_units"]):
            raise ValueError("Endpoint differs from commercial analysis")
        for kind in ("market", "owner"):
            parts = [v[side] for v in views if v["kind"] == kind]
            for field in ("open", "count", "covered", "ticks"):
                if e[field] is not None and e[field] != sum(g[field] for g in parts):
                    raise ValueError("Segment endpoints do not reconcile")
    if portfolio["open_delta"] != movement["net_change_cents"]:
        raise ValueError("Open movement does not reconcile")
    return {"version": 1, "currency": movement["currency"],
            "previous": movement["previous_date"], "current": movement["current_date"],
            "ticks_per_minor_unit": TICKS, "records": records, "views": views,
            "sources": [{k: m[k] for k in ("as_of", "scope", "currency", "records",
                         "csv_sha256", "commercial_details_sha256", "commercial_summary_sha256",
                         "advanced_fields_sha256") if k in m} for m in (previous[0], current[0])]}
