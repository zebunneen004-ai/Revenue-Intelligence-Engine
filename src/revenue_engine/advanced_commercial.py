"""Advanced commercial analysis of one verified synthetic Salesforce capture."""
from __future__ import annotations

import argparse
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from getpass import getpass
import json
from pathlib import Path

from .commercial_brief import load_commercial, verified_bytes, money, percent
from .salesforce_readonly import SalesforceError, validate_origin


def probability(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal, str)):
        raise ValueError("Invalid probability")
    p = Decimal(str(value))
    if not p.is_finite() or not 0 <= p <= 100:
        raise ValueError("Probability outside 0–100")
    return p


def extract_fields(records):
    result = {}
    for r in records:
        oid = r["Id"]
        if oid in result:
            raise ValueError("Duplicate advanced opportunity")
        p = probability(r["Probability"])
        step = r["NextStep"]
        if step is not None and not isinstance(step, str):
            raise ValueError("Invalid next step")
        # Retain presence only, not free-text CRM notes.
        result[oid] = {"probability": str(p) if p is not None else None,
                       "next_step_present": bool(step and step.strip())}
    return result


def calculate(manifest, summary, details, advanced):
    day = date.fromisoformat(manifest["as_of"])
    if set(advanced) != {r["opportunity_id"] for r in details} or len(advanced) != len(details):
        raise ValueError("Advanced fields do not reconcile to commercial population")
    for item in advanced.values():
        if set(item) != {"probability", "next_step_present"} or type(item["next_step_present"]) is not bool:
            raise ValueError("Invalid advanced field contract")
        probability(item["probability"])
    opened = [r for r in details if r["status"] == "open"]
    total = sum(r["amount_minor_units"] for r in opened)
    if total != summary["open_pipeline_minor_units"] or len(opened) != summary["status_counts"]["open"]:
        raise ValueError("Open totals do not reconcile")

    def group(rows):
        exact = Decimal(0)
        covered = []
        for r in rows:
            p = probability(advanced[r["opportunity_id"]]["probability"])
            if p is not None:
                exact += Decimal(r["amount_minor_units"]) * p / 100
                covered.append(r)
        amount = sum(r["amount_minor_units"] for r in rows)
        return {"count": len(rows), "amount_minor_units": amount,
                "weighted_minor_units": int(exact.quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if len(covered) == len(rows) else None,
                "known_probability_weighted_minor_units": int(exact.quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
                "probability_covered_count": len(covered),
                "probability_covered_minor_units": sum(r["amount_minor_units"] for r in covered),
                "opportunity_ids": sorted(r["opportunity_id"] for r in rows)}

    def month_after(d):
        return date(d.year + (d.month == 12), d.month % 12 + 1, 1)

    nxt = month_after(day)
    after = month_after(nxt)
    periods = {"current_month_remaining": [r for r in opened if day <= r["close_date"] < nxt],
               "next_calendar_month": [r for r in opened if nxt <= r["close_date"] < after],
               "next_90_days_including_today": [r for r in opened if day <= r["close_date"] < day+timedelta(days=90)]}
    categories = sorted({r["forecast_category"] for r in opened} | {"Commit", "Best Case", "Pipeline"})

    def breakdown(rows, field, keys):
        return {k: group([r for r in rows if r[field] == k]) for k in keys}

    forecast = breakdown(opened, "forecast_category", categories)
    types = breakdown(opened, "opportunity_type", sorted({r["opportunity_type"] for r in opened}))
    if sum(g["amount_minor_units"] for g in forecast.values()) != total or sum(g["count"] for g in forecast.values()) != len(opened):
        raise ValueError("Forecast breakdown does not reconcile")
    if sum(g["amount_minor_units"] for g in types.values()) != total:
        raise ValueError("Type breakdown does not reconcile")
    missing = [r for r in opened if not advanced[r["opportunity_id"]]["next_step_present"]]
    overdue = [r for r in opened if r["close_date"] < day]
    cb = [r for r in opened if r["forecast_category"] in ("Commit", "Best Case")]
    top = sorted(opened, key=lambda r: (-r["amount_minor_units"], r["opportunity_id"]))[:5]
    flags = {"missing_next_step": group(missing),
             "commit_best_case_missing_next_step": group([r for r in cb if not advanced[r["opportunity_id"]]["next_step_present"]]),
             "past_due": group(overdue),
             "unclassified_type": group([r for r in opened if r["opportunity_type"] == "(Not set)"]),
             "top_five_open_deals": group(top)}
    return {"as_of": day.isoformat(), "currency": manifest["currency"],
            "open": group(opened), "forecast_categories": forecast,
            "commit_plus_best_case": group(cb), "opportunity_types": types,
            "focus_periods": {k: {"total": group(v), "forecast_categories": breakdown(v, "forecast_category", categories)} for k,v in periods.items()},
            "review_indicators": flags,
            "limitations": ["Synthetic records only; no production access.",
              "Weighted pipeline uses CRM probabilities; not a calibrated forecast. Missing probabilities are not treated as zero.",
              "Weighted amounts rounded once per group to the nearest minor unit, half up; independently rounded groups may differ by a minor unit.",
              "Current month excludes past-due dates; 90 days includes today through day 89. Focus periods overlap; do not sum.",
              "Review indicators overlap; missing next step is not evidence of inactivity.",
              "New Customer is the Developer Edition type, not an approved employer New Business mapping.",
              "No weekly movement or inferred revenue is asserted from this single capture."]}


def load_advanced(folder):
    manifest, summary, details = load_commercial(folder)
    advanced = json.loads(verified_bytes(Path(folder), "advanced_fields.json", manifest, "advanced_fields_sha256"))
    return calculate(manifest, summary, details, advanced)


def report(result):
    cur = result["currency"]
    def line(label, g):
        weighted = money(g["weighted_minor_units"], cur) if g["weighted_minor_units"] is not None else "N/A (incomplete probability coverage)"
        return f"{label}: {g['count']} deals | {money(g['amount_minor_units'], cur)} | weighted {weighted}"
    lines = ["# Advanced commercial review", "", f"Reporting date: {result['as_of']} (GST)", "",
             line("Open pipeline", result["open"]), "", "## Forecast composition", ""]
    lines += [line(k,v) for k,v in result["forecast_categories"].items()]
    lines += [line("Commit + Best Case", result["commit_plus_best_case"]), "", "## Closing focus", ""]
    for k,v in result["focus_periods"].items():
        lines += [line(k.replace("_"," "), v["total"]), line("  Commit",v["forecast_categories"]["Commit"]),
                  line("  Best Case",v["forecast_categories"]["Best Case"])]
    lines += ["", "## Opportunity classification", ""] + [line(k,v) for k,v in result["opportunity_types"].items()]
    actions = {"missing_next_step":"Ask owners to record the next agreed action.",
               "commit_best_case_missing_next_step":"Prioritise these higher forecast-category deals for follow-up.",
               "past_due":"Confirm status and realistic close dates; do not assume loss.",
               "unclassified_type":"Confirm customer classification before scoped reporting.",
               "top_five_open_deals":"Review concentration and dependencies in the largest deals."}
    lines += ["", "## Management review indicators", ""]
    for k,g in result["review_indicators"].items():
        lines += [f"- {k.replace('_',' ').capitalize()}: {g['count']} deals, {money(g['amount_minor_units'],cur)} ({percent(g['amount_minor_units'],result['open']['amount_minor_units'])} of open pipeline). {actions[k]}"]
    lines += ["", "## Interpretation", ""] + ["- "+x for x in result["limitations"]]
    return "\n".join(lines)+"\n"


def main():
    from .salesforce_snapshot import capture, save_snapshot
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--domain", required=True)
    p.add_argument("--currency", required=True, choices=["USD","AED","EUR","GBP"])
    p.add_argument("--confirm-single-currency", action="store_true")
    args = p.parse_args()
    try:
        origin = validate_origin(args.domain)
        rows, manifest, details, summary, advanced = capture(origin, getpass("Consumer Key: "), getpass("Consumer Secret: "),
            args.currency, single_currency_confirmed=args.confirm_single_currency, include_commercial=True, include_advanced=True)
        out = save_snapshot(rows, manifest, commercial=(details,summary), advanced=advanced)
        result = load_advanced(out)
        brief = report(result)
        (out/"advanced_commercial.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
        (out/"advanced_commercial.md").write_text(brief,encoding="utf-8")
        print(brief)
        print("PASS — advanced commercial review saved:", out.resolve())
        return 0
    except (SalesforceError, ValueError, OSError, KeyError, TypeError, ArithmeticError):
        print("Advanced review failed: check field access, credentials, currency or snapshot integrity.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
