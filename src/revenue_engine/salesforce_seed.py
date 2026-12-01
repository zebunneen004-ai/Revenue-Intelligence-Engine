"""Generate a reproducible fictional CRM seed batch; does not connect or write to Salesforce."""
from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
from pathlib import Path
import random

MARKETS = ("United Arab Emirates", "Saudi Arabia", "Qatar", "Kuwait", "Bahrain", "Oman")
OPEN_STAGES = ("Prospecting", "Qualification", "Proposal/Price Quote", "Negotiation/Review")
PREFIX = "SYN - V2 Seed 01"
PRODUCTS = ("Analytics", "Research", "Workflow", "Compliance", "Enterprise Software")


def generate(as_of: date, seed: int = 42) -> tuple[dict, dict]:
    rng = random.Random(seed)
    records = []
    counts = {"open": 0, "won": 0, "lost": 0}
    open_minor = 0
    for i in range(24):
        account_ref = f"A{i+1:03}"
        children = []
        for j in range(5):
            n = i * 5 + j
            # Deliberate mix of open/won/lost cases, not a fitted commercial model.
            bucket = n % 10
            status = "won" if bucket in (0, 1) else "lost" if bucket == 2 else "open"
            stage = ("Closed Won" if status == "won" else "Closed Lost" if status == "lost"
                     else OPEN_STAGES[(n // 10 + j) % len(OPEN_STAGES)])
            amount = rng.randrange(5_000, 180_001, 500)
            offset = rng.randint(1, 120) if status == "open" else -rng.randint(0, 60)
            children.append({
                "attributes": {"type": "Opportunity", "referenceId": f"O{n+1:03}"},
                "Name": f"{PREFIX} Opportunity {n+1:03} - {PRODUCTS[j]}",
                "Amount": amount,
                "StageName": stage,
                "CloseDate": (as_of + timedelta(days=offset)).isoformat(),
            })
            counts[status] += 1
            if status == "open":
                open_minor += amount * 100
        records.append({
            "attributes": {"type": "Account", "referenceId": account_ref},
            "Name": f"{PREFIX} Account {i+1:03}",
            "BillingCountry": MARKETS[i % len(MARKETS)],
            "Opportunities": {"records": children},
        })
    return {"records": records}, {
        "seed": seed, "reference_date": as_of.isoformat(), "name_prefix": PREFIX,
        "accounts": len(records), "opportunities": sum(counts.values()), "status_counts": counts,
        "expected_open_amount_minor_units": open_minor, "assumed_org_currency": "USD",
        "note": "Synthetic seed batch only; excludes existing records. No exchange-rate conversion.",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--as-of", required=True, type=date.fromisoformat)
    args = p.parse_args()
    tree, manifest = generate(args.as_of)
    out = Path("build") / "salesforce_seed"
    out.mkdir(parents=True, exist_ok=True)
    (out / "seed.json").write_text(json.dumps(tree, indent=2) + "\n", encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
