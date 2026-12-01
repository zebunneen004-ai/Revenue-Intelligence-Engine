"""Generate a separate fictional enriched CRM batch, without CRM access."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
import json
from pathlib import Path
import random

from .salesforce_seed import MARKETS, PRODUCTS

PREFIX = "SYN - V2 Enriched 02"
OPEN_STAGES = (("Prospecting", 10, "Pipeline"), ("Qualification", 10, "Pipeline"),
               ("Needs Analysis", 20, "Pipeline"), ("Value Proposition", 50, "Pipeline"),
               ("Id. Decision Makers", 60, "Pipeline"), ("Perception Analysis", 70, "Best Case"),
               ("Proposal/Price Quote", 75, "Best Case"), ("Negotiation/Review", 90, "Commit"))
TYPES = ("New Customer", "New Customer", "Existing Customer - Upgrade",
         "Existing Customer - Replacement", "Existing Customer - Downgrade")
NEXT_STEPS = ("Confirm decision maker", "Schedule product demonstration",
              "Review proposal with customer", "Confirm procurement timeline",
              "Confirm contract approval")


def generate(as_of: date, seed: int = 82):
    rng = random.Random(seed)
    accounts, expected = [], []
    for i in range(24):
        account_name = f"{PREFIX} Account {i+1:03}"
        children = []
        for j in range(5):
            n = i * 5 + j
            bucket = n % 10
            status = "won" if bucket in (0, 1) else "lost" if bucket == 2 else "open"
            stage, probability, category = (("Closed Won", 100, "Closed") if status == "won" else
                ("Closed Lost", 0, "Omitted") if status == "lost" else
                OPEN_STAGES[(n // 10 + j) % len(OPEN_STAGES)])
            amount = rng.randrange(5000, 180001, 500)
            offset = rng.randint(0, 120) if status == "open" else -rng.randint(0, 60)
            if status == "open" and n % 13 == 0:
                offset = -rng.randint(1, 21)
            typ = TYPES[(i+j) % len(TYPES)]
            if status == "open" and n % 19 == 0:
                typ = None
            next_step = NEXT_STEPS[(i+j) % len(NEXT_STEPS)] if status == "open" and n % 4 != 0 else None
            name = f"{PREFIX} Opportunity {n+1:03} - {PRODUCTS[j]}"
            item = {"Name": name, "Amount": amount, "StageName": stage,
                    "CloseDate": (as_of + timedelta(days=offset)).isoformat(),
                    "Probability": probability, "ForecastCategoryName": category}
            if typ is not None:
                item["Type"] = typ
            if next_step is not None:
                item["NextStep"] = next_step
            children.append({"attributes": {"type": "Opportunity", "referenceId": f"E{n+1:03}"}, **item})
            expected.append({"account_name": account_name, "market": MARKETS[i % 6],
                             "status": status, **item})
        accounts.append({"attributes": {"type": "Account", "referenceId": f"EA{i+1:03}"},
                         "Name": account_name, "BillingCountry": MARKETS[i % 6],
                         "Opportunities": {"records": children}})
    opened = [r for r in expected if r["status"] == "open"]
    groups = defaultdict(lambda: {"count": 0, "amount_minor_units": 0})
    for row in opened:
        g = groups[row["ForecastCategoryName"]]
        g["count"] += 1
        g["amount_minor_units"] += row["Amount"] * 100
    manifest = {"name_prefix": PREFIX, "seed": seed, "reference_date": as_of.isoformat(),
                "accounts": len(accounts), "opportunities": len(expected),
                "status_counts": dict(Counter(r["status"] for r in expected)),
                "open_pipeline_minor_units": sum(r["Amount"] * 100 for r in opened),
                "weighted_open_minor_units": sum(r["Amount"] * r["Probability"] for r in opened),
                "open_by_forecast_category": dict(groups),
                "open_missing_type": sum("Type" not in r for r in opened),
                "open_missing_next_step": sum("NextStep" not in r for r in opened),
                "open_past_due": sum(date.fromisoformat(r["CloseDate"]) < as_of for r in opened),
                "currency_assumption": "USD",
                "note": "Separate fictional batch; excludes existing records. Probabilities are assigned examples, not calibrated predictions. Products are name labels only; no product line items or extra owners are created."}
    return {"records": accounts}, manifest, expected


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--as-of", required=True, type=date.fromisoformat)
    args = p.parse_args()
    tree, manifest, expected = generate(args.as_of)
    out = Path("build") / "salesforce_enriched_seed"
    out.mkdir(parents=True, exist_ok=True)
    for filename, obj in (("seed.json", tree), ("manifest.json", manifest), ("expected.json", expected)):
        (out / filename).write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    print("Generated locally only:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
