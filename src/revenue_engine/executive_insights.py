"""Generate deterministic executive findings with traceable opportunity evidence."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date
import json
from pathlib import Path

from .commercial_brief import load_commercial, money, percent


def generate(manifest, summary, details):
    day = date.fromisoformat(manifest["as_of"])
    cur = manifest["currency"]
    opened = [r for r in details if r["status"] == "open"]
    total = sum(r["amount_minor_units"] for r in opened)
    if len(opened) != summary["status_counts"]["open"] or total != summary["open_pipeline_minor_units"]:
        raise ValueError("Insight input does not reconcile")
    findings = []

    def add(code, title, rows, finding, action, kind="review"):
        value = sum(r["amount_minor_units"] for r in rows)
        findings.append(dict(code=code, title=title, kind=kind, finding=finding,
            recommended_action=action, open_deals=len(rows), amount_minor_units=value,
            share_of_open_pipeline=percent(value, total),
            opportunity_ids=sorted(r["opportunity_id"] for r in rows)))

    missing = [r for r in opened if r["opportunity_type"] == "(Not set)"]
    if missing:
        value = sum(r["amount_minor_units"] for r in missing)
        add("missing_type", "Opportunity classification", missing,
            f"{len(missing)} of {len(opened)} open opportunities have no opportunity type, representing {money(value, cur)} ({percent(value, total)} of open pipeline).",
            "Ask the opportunity owners to confirm classifications before publishing a New Business-only view. Keep these records in the all-types total.")

    overdue = [r for r in opened if r["close_date"] < day]
    if overdue:
        add("overdue", "Past-due closing dates", overdue,
            f"{len(overdue)} open opportunities worth {money(sum(r['amount_minor_units'] for r in overdue), cur)} have a close date before the reporting date.",
            "Ask owners to confirm the current status and realistic close dates. Do not classify these opportunities as lost without evidence.")

    near = [r for r in opened if 0 <= (r["close_date"] - day).days <= 60]
    if near:
        value = sum(r["amount_minor_units"] for r in near)
        add("near_term", "Near-term closing pipeline", near,
            f"{len(near)} opportunities worth {money(value, cur)} are scheduled to close from the reporting date through day 60, accounting for {percent(value, total)} of open pipeline.",
            "Prioritise confirmation of closing expectations and next steps for these opportunities. The value is unweighted pipeline, not forecast revenue.")

    markets = defaultdict(list)
    for row in opened:
        markets[row["market"]].append(row)
    if markets and total:
        ranked = sorted(markets.items(), key=lambda p: (-sum(r["amount_minor_units"] for r in p[1]), p[0]))
        leaders = ranked[:3]
        lead_rows = [r for _, rows in leaders for r in rows]
        value = sum(r["amount_minor_units"] for r in lead_rows)
        add("market_mix", "Geographic pipeline concentration", lead_rows,
            f"{', '.join(name for name, _ in leaders)} together account for {money(value, cur)} ({percent(value, total)}) of open pipeline.",
            "Review these markets first for exposure to changes in larger deals. Billing country is not assigned sales territory.", "context")

    if opened and len({r["owner_id"] for r in opened}) == 1:
        add("single_owner", "Owner coverage", opened,
            f"All {len(opened)} open opportunities are assigned to one owner ID.",
            "Confirm that the captured owner population is appropriate before comparing BDM performance. In the current synthetic demo this reflects limited seed diversity.")
    if opened and len({r["forecast_category"] for r in opened}) == 1:
        category = opened[0]["forecast_category"]
        add("single_category", "Forecast category coverage", opened,
            f"All {len(opened)} open opportunities are classified in one forecast category: {category}.",
            "Confirm forecast classifications and visibility before interpreting Commit or Best Case. A single category does not establish that management expectations are correct.")

    return {"source": "synthetic_salesforce_snapshot", "as_of": day.isoformat(), "currency": cur,
            "open_deals": len(opened), "open_pipeline_minor_units": total,
            "findings": findings, "unavailable": [
                "Week-on-week changes require two comparable captures on different reporting dates.",
                "Activity and stage-age alerts require activity records and stage history.",
                "Duplicate detection requires richer identity and product fields; no records are automatically excluded.",
                "Quota attainment requires verified targets and a defined revenue basis.",
                "Predictive risk requires validated models and appropriate historical data."],
            "limitations": ["All records are fictional; no production data.",
                "Findings may overlap; their values must not be added together.",
                "Amounts are unweighted open pipeline, not realised revenue or estimated losses.",
                "Actions are review suggestions, not approved business rules.",
                "No LLM or external service is used."]}


def render(result):
    lines = ["# Executive commercial highlights", "",
             f"Reporting date: {result['as_of']} (GST) | Synthetic Salesforce data only.",
             f"Open pipeline: {money(result['open_pipeline_minor_units'], result['currency'])} across {result['open_deals']} opportunities.", ""]
    for i, item in enumerate(result["findings"], 1):
        lines += [f"## {i}. {item['title']}", "", item["finding"], "",
                  "Suggested action: " + item["recommended_action"], "",
                  f"Evidence: {item['open_deals']} opportunity IDs in executive_insights.json.", ""]
    if not result["findings"]:
        lines += ["No review findings generated for the captured open population.", ""]
    lines += ["## Not assessed", ""] + ["- " + s for s in result["unavailable"]]
    lines += ["", "## Interpretation", ""] + ["- " + s for s in result["limitations"]]
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot", type=Path)
    args = p.parse_args()
    try:
        result = generate(*load_commercial(args.snapshot))
        brief = render(result)
        (args.snapshot / "executive_insights.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
        (args.snapshot / "executive_insights.md").write_text(brief, encoding="utf-8")
        print(brief)
        print("PASS — saved executive insights:", args.snapshot.resolve())
        return 0
    except (ValueError, OSError, KeyError, TypeError, ArithmeticError):
        print("Executive insights failed: invalid or unreconciled commercial snapshot.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
