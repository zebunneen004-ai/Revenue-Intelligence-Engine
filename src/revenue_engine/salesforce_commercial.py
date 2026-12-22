"""Reconciled commercial breakdowns from the same normalized opportunity capture."""
from datetime import date
from collections import Counter

from .salesforce_readonly import SalesforceError

MARKETS = {"United Arab Emirates", "Saudi Arabia", "Qatar", "Kuwait", "Bahrain", "Oman"}
DETAIL_FIELDS = ("opportunity_id", "account_id", "market", "owner_id", "stage",
                 "forecast_category", "opportunity_type", "close_date", "status",
                 "amount_minor_units", "currency")


def required_text(value, label):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise SalesforceError("Missing or invalid " + label)
    return value


def enrich(records, accounts, snapshot):
    mapping = {}
    for account in accounts:
        aid = required_text(account.get("Id"), "account ID")
        if aid in mapping:
            raise SalesforceError("Duplicate account ID")
        if not required_text(account.get("Name"), "account name").startswith("SYN - "):
            raise SalesforceError("Non-synthetic account")
        market = account.get("BillingCountry")
        if market not in MARKETS:
            raise SalesforceError("Unmapped account billing country")
        mapping[aid] = market

    details = []
    seen = set()
    for rec in records:
        oid = required_text(rec.get("Id"), "opportunity ID")
        aid = required_text(rec.get("AccountId"), "linked account ID")
        if oid in seen or oid not in snapshot.rows or aid not in mapping:
            raise SalesforceError("Duplicate, unmatched opportunity or missing visible synthetic account")
        seen.add(oid)
        close = required_text(rec.get("CloseDate"), "close date")
        if date.fromisoformat(close).isoformat() != close:
            raise SalesforceError("Invalid close date")
        item = snapshot.rows[oid]
        details.append(dict(opportunity_id=oid, account_id=aid, market=mapping[aid],
            owner_id=required_text(rec.get("OwnerId"), "owner ID"),
            stage=required_text(rec.get("StageName"), "stage"),
            forecast_category=rec.get("ForecastCategoryName") or "(Not set)",
            opportunity_type=rec.get("Type") or "(Not set)",
            close_date=close, status=item.status, amount_minor_units=item.cents,
            currency=snapshot.currency))
    if seen != set(snapshot.rows):
        raise SalesforceError("Incomplete commercial detail")
    open_rows = [d for d in details if d["status"] == "open"]
    total = sum(d["amount_minor_units"] for d in open_rows)
    def grouped(field):
        groups = {}
        for d in open_rows:
            label = required_text(d[field], field)
            g = groups.setdefault(label, {"open_deals": 0, "open_pipeline_minor_units": 0})
            g["open_deals"] += 1
            g["open_pipeline_minor_units"] += d["amount_minor_units"]
        if (sum(g["open_deals"] for g in groups.values()) != len(open_rows)
                or sum(g["open_pipeline_minor_units"] for g in groups.values()) != total):
            raise SalesforceError("Commercial totals failed reconciliation")
        return dict(sorted(groups.items()))

    counts = Counter(d["status"] for d in details)
    return details, {"currency": snapshot.currency, "accounts": len(mapping),
        "status_counts": {s: counts[s] for s in ("open", "won", "lost")},
        "open_pipeline_minor_units": total,
        "accounts_by_market": dict(sorted(Counter(mapping.values()).items())),
        "open_pipeline_by_market": grouped("market"),
        "open_pipeline_by_stage": grouped("stage"),
        "open_pipeline_by_forecast_category": grouped("forecast_category"),
        "open_pipeline_by_opportunity_type": grouped("opportunity_type"),
        "open_pipeline_by_owner_id": grouped("owner_id"),
        "limitations": ["Billing country is not an assigned sales territory.",
            "Account and opportunity queries are separate, not an atomic transaction.",
            "Only visible synthetic records are included. Pipeline is unweighted, not a forecast.",
            "Opportunity type and forecast category may be unset; missing values remain explicit."]}
