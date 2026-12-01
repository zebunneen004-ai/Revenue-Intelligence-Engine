"""Evidence-backed pipeline movement report; explicit fictional demo or two captured snapshots."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path

from .commercial_brief import money, verified_bytes
from .v2_pipeline import make_snapshot, load_snapshot, reconcile

LABELS = {
    "newly_observed_open": "Newly observed open deals",
    "reopened": "Reopened deals",
    "closed_won": "Removed from pipeline: won",
    "closed_lost": "Removed from pipeline: lost",
    "missing_from_current": "Missing from latest capture (investigate)",
    "amount_increase": "Increased deal values",
    "amount_decrease": "Decreased deal values",
}


def captured(folder):
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    verified_bytes(folder, "opportunities.csv", manifest, "csv_sha256")
    if manifest["scope"] != "synthetic-opportunities-all-statuses":
        raise ValueError("Unexpected capture scope")
    snap = load_snapshot(folder / "opportunities.csv",
                         as_of=date.fromisoformat(manifest["as_of"]),
                         scope=manifest["scope"], currency=manifest["currency"])
    if (len(snap.rows) != manifest["records"] or
            sum(r.cents for r in snap.rows.values() if r.status == "open")
            != manifest["open_pipeline_minor_units"]):
        raise ValueError("Snapshot manifest totals do not reconcile")
    return snap


def demo_pair():
    """Independent fictional example, never written into the capture directory."""
    def build(day, values):
        return make_snapshot(
            [dict(opportunity_id="DEMO-" + k, status=s, amount=str(v), currency="USD")
             for k, s, v in values],
            as_of=day, scope="fictional-weekly-movement-demo", currency="USD")
    previous = build(date(2026, 11, 25), [
        ("A", "open", 100000), ("B", "open", 60000), ("C", "open", 80000),
        ("D", "open", 40000), ("E", "open", 20000), ("F", "lost", 30000),
        ("G", "open", 50000)])
    current = build(date(2026, 12, 2), [
        ("A", "won", 100000), ("B", "lost", 60000), ("C", "open", 100000),
        ("D", "open", 30000), ("F", "open", 30000), ("G", "open", 50000),
        ("H", "open", 150000)])
    return previous, current


def render(result, *, demo):
    cur = result["currency"]
    counts = Counter(row["movement"] for row in result["evidence"])
    lines = ["# Pipeline movement report", "",
             "FICTIONAL DEMO — not captured from Salesforce." if demo else
             "Synthetic Salesforce captures — not production data.", "",
             f"Comparison: {result['previous_date']} to {result['current_date']}",
             f"Opening pipeline: {money(result['opening_pipeline_cents'], cur)}",
             f"Closing pipeline: {money(result['closing_pipeline_cents'], cur)}",
             f"Net change: {money(result['net_change_cents'], cur)}", "",
             "| Movement | Deals | Change |", "|---|---:|---:|"]
    for key, label in LABELS.items():
        lines.append(f"| {label} | {counts[key]} | {money(result['movement_cents'][key], cur)} |")
    lines += ["", "Reconciliation: opening pipeline + all movements = closing pipeline (PASS).",
              f"Missing open opportunities requiring investigation: {result['unresolved_missing_count']}.",
              "Closed-won and closed-lost movements use prior open amounts, not booked revenue.",
              "Newly observed does not prove newly created; missing does not prove lost.",
              "Capture completeness and identical source organization are not independently proven.",
              "No forecast or causal conclusion is implied.", ""]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--demo", action="store_true")
    p.add_argument("--previous", type=Path)
    p.add_argument("--current", type=Path)
    args = p.parse_args()
    if args.demo and (args.previous or args.current):
        p.error("--demo cannot be mixed with captured snapshots")
    if not args.demo and not (args.previous and args.current):
        p.error("Supply --demo or both --previous and --current")
    try:
        a, b = demo_pair() if args.demo else (captured(args.previous), captured(args.current))
        result = reconcile(a, b)
        result["source"] = "fictional_demo" if args.demo else "synthetic_salesforce_captures"
        out = Path("build") / ("movement_demo" if args.demo else "movement_reports") / (
            result["previous_date"] + "_to_" + result["current_date"])
        out.mkdir(parents=True, exist_ok=True)
        brief = render(result, demo=args.demo)
        (out / "movement.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        (out / "movement.md").write_text(brief, encoding="utf-8")
        print(brief)
        print("Saved:", out)
        return 0
    except (ValueError, OSError, KeyError, TypeError, ArithmeticError) as exc:
        print("Movement report failed:", str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
