"""Build an offline, read-only review from synthetic commercial captures."""
import argparse
from datetime import date
from decimal import InvalidOperation
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .salesforce_commercial import enrich
from .salesforce_snapshot import SCOPE, save_snapshot
from .v2_pipeline import make_snapshot
from .weighted_bridge import build, read_capture


def demo_capture(root, current, *, scale=False):
    """Write a small, fictional GCC scenario through the regular capture contract."""
    day = date(2026, 12, 14 if current else 7)
    countries = ("United Arab Emirates", "Saudi Arabia", "Kuwait", "Oman", "Qatar", "Bahrain")
    rows, records, accounts, advanced = [], [], [], {}
    # Amounts in thousands of AED. Entries include simultaneous revisions,
    # two scope transfers and one disappearing opportunity.
    changes = {
        1: ((800, 80), (1000, 35)),
        2: ((600, 65), (600, 25)),
        3: ((300, 50), (450, 60)),
        4: ((500, 60), (400, 60)),
        5: ((420, 85), (420, 100, "won")),
        6: ((300, 40), (300, 0, "lost")),
        7: ((150, 40), None),
        8: ((220, 0, "lost"), (220, 50)),
        9: (None, (1200, 20)),
        10: (None, (350, 30)),
        11: ((400, 55), (400, 55)),
        12: ((250, 45), (250, 45)),
    }
    # Scale mode repeats the identical transitions with distinct identities.
    for index in range(28 * (750 if scale else 1)):
        replica, number = divmod(index, 28)
        n = number + 1
        state = changes[n][int(current)] if n in changes else (100 + n * 10, 20 + (n % 7) * 10)
        if state is None:
            continue
        amount, pct, *outcome = state
        status = outcome[0] if outcome else "open"
        oid, aid = f"DEAL-{n:03}", f"ACCOUNT-{n:03}"
        owner = "REP-" + "ABCD"[(n - 1 + int(current and n == 11)) % 4]
        if scale:
            oid += f"-{replica}"
            aid += f"-{replica}"
            owner += f"-{replica % 25:02}"
        market = countries[(n - 1 + int(current and n == 12)) % 6]
        close = "2026-12-10" if n in (2, 14) else "2026-12-28"
        if current and n in (1, 3, 17):
            close = "2027-01-15"
        if status != "open":
            close = "2026-12-12" if current else "2026-12-04"
        category = "Commit" if pct >= 75 else "Best Case" if pct >= 55 else "Pipeline"
        rows.append(dict(opportunity_id=oid, currency="AED", status=status, amount=str(amount * 1000)))
        accounts.append(dict(Id=aid, Name=f"SYN - Account {n}", BillingCountry=market))
        records.append(dict(Id=oid, AccountId=aid, OwnerId=owner, CloseDate=close,
                            StageName="Proposal" if not outcome else "Closed " + status.title(),
                            ForecastCategoryName=category if not outcome else "Closed",
                            Type="New Customer"))
        advanced[oid] = dict(probability=str(pct), next_step_present=n not in (3, 9, 19, 24))
    snap = make_snapshot(rows, as_of=day, currency="AED", scope=SCOPE)
    total = sum(v.cents for v in snap.rows.values() if v.status == "open")
    manifest = dict(as_of=day.isoformat(), currency="AED", records=len(rows), scope=SCOPE,
                    open_pipeline_minor_units=total)
    return save_snapshot(rows, manifest, root=root / day.isoformat(),
                         commercial=enrich(records, accounts, snap), advanced=advanced)


def demo(*, scale=False):
    with TemporaryDirectory() as root:
        data = build(*(read_capture(demo_capture(Path(root), flag, scale=scale))
                       for flag in (False, True)))
    if scale:
        v = data["views"][0]
        actual = (len(data["records"]), len(data["views"]), v["open_delta"],
                  v["weighted_delta"], v["high"]["count"], v["high"]["amount"])
        if actual != (21000, 107, 86250000000, -41400000000, 3000, 118500000000):
            raise ValueError("Scale scenario failed reference totals")
    return data


def main(argv=None):
    from .review_html import render
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--scale-demo", action="store_true",
                      help="Repeat the fictional scenario with 21,000 distinct deals")
    parser.add_argument("--previous-snapshot", type=Path)
    parser.add_argument("--current-snapshot", type=Path)
    parser.add_argument("--confirm-comparable-captures", action="store_true",
                        help="Both synthetic captures cover the same organization and visibility")
    parser.add_argument("--output", type=Path, required=True, help="New directory")
    args = parser.parse_args(argv)
    inputs = (args.previous_snapshot, args.current_snapshot, args.confirm_comparable_captures)
    offline = args.demo or args.scale_demo
    if (offline and any(inputs)) or (not offline and not all(inputs)):
        parser.error("Choose one demo mode or both snapshot paths with --confirm-comparable-captures")
    try:
        data = demo(scale=args.scale_demo) if offline else build(*(read_capture(p) for p in inputs[:2]))
        data["source"] = "operator_confirmed_synthetic_captures"
        if offline:
            data["source"] = "scale_demo" if args.scale_demo else "offline_demo"
        html = render(data)
        ledger = json.dumps(data, allow_nan=False, indent=2)
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output / "ledger.json").write_text(ledger + "\n", encoding="utf-8")
        (args.output / "review.html").write_text(html, encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, InvalidOperation) as exc:
        parser.error(str(exc))
    print("Saved synthetic review and ledger in", args.output)
    print("CRM weighting only. Keep capture-derived reports private.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
