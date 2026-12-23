"""Build the app's demo: one simulated Gulf software business, seen on two Fridays and through its stage history.

Every figure in the demo comes from these three files, and all three come from the same simulated deals.

  python scripts/make_app_demo.py
"""
import csv
import gzip
import io
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

SEED, DEALS = 4207, 7600
PREVIOUS, CURRENT = "2026-12-11", "2026-12-18"
SLOW_MARKET, SLOWS, SPEED = "Saudi Arabia", "2026-11-20", 0.35
FOLDER = Path("src/revenue_engine/web/demo")
MARKETS = {"UAE": "United Arab Emirates"}
CHANCE = {"Prospect": 10, "Develop": 25, "Propose": 50, "Contract": 75, "Closed Won": 100, "Closed Lost": 0}
FIRST = ("Layla", "Omar", "Sara", "Yusuf", "Hana", "Karim", "Noor", "Tariq", "Maya", "Rami", "Dana", "Faris", "Leen", "Zaid", "Rima", "Sami", "Huda", "Adel")
A = ("Amber", "Basalt", "Cedar", "Coral", "Copper", "Falcon", "Garnet", "Harbour", "Indigo", "Juniper", "Lantern", "Marble", "Mosaic",
     "Oasis", "Onyx", "Palm", "Pearl", "Quartz", "Saffron", "Sandstone", "Sapphire", "Summit", "Tamarind", "Topaz", "Willow")
B = ("Bridge", "Bay", "Crest", "Field", "Gate", "Grove", "Haven", "Hill", "Line", "Point", "Reef", "Ridge", "Rock", "Stone", "Way", "Well", "Wharf", "Yard")
KIND = {"Technology": "Systems", "Financial Services": "Finance", "Professional Services": "Advisory", "Industrial": "Industries",
        "Logistics": "Logistics", "Healthcare": "Clinics"}
HEAD = ("Opportunity ID", "Opportunity Name", "Opportunity Owner", "Billing Country", "Stage", "Stage Duration", "Amount", "Currency",
        "Probability (%)", "Forecast Category", "Close Date", "Next Step", "Last Activity")
STEPS = ("Confirm budget holder", "Send revised quote", "Security review call", "Demo for finance team", "Agree contract terms",
         "Follow up on proposal", "Book steering meeting", "Get signature date")


def business():
    """Simulate the deals, then slow one market's clock for the last few weeks."""
    import pandas as pd
    import yaml
    from recovery_study import slow_clock
    from revenue_engine.simulate import clean_for_model, generate
    cfg = yaml.safe_load(Path("config/scale20k.yaml").read_text(encoding="utf-8"))
    cfg["seed"] = SEED
    cfg["simulation"].update(n_opportunities=DEALS, n_accounts=1600, regime_shift_enabled=False, end_date="2027-04-30")
    raw = clean_for_model(generate(cfg))
    region = raw["opportunities"].account_id.map(raw["accounts"].set_index("account_id").region)
    slow = set(raw["opportunities"].opportunity_id[region.eq(SLOW_MARKET)])
    speed = np.ones(240)
    speed[(pd.Timestamp(SLOWS) - pd.Timestamp("2023-06-02")).days // 7:] = SPEED
    late = slow_clock(raw, speed)
    for name in ("stage_history", "amount_history"):
        mask = raw[name].opportunity_id.isin(slow)
        raw[name].loc[mask] = late[name].loc[mask]
    return raw


def deals(raw):
    """Everything a CRM would know about each deal, with dates."""
    import pandas as pd
    from make_outlook_demo import history
    opp = raw["opportunities"].set_index("opportunity_id")
    accounts = raw["accounts"].set_index("account_id")
    rng = np.random.default_rng([SEED, 9])
    names = [a + b.lower() for a in A for b in B]
    rng.shuffle(names)
    kinds, used = accounts.industry.map(KIND), {}
    for i, account in enumerate(accounts.index):
        used[account] = f"{names[i % len(names)]} {kinds[account]}"
    reps = {r: f"{FIRST[i]} {'ABCDEFGHJKLMNPRSTW'[(7 * i) % 18]}." for i, r in enumerate(raw["reps"].rep_id)}
    out = {}
    for oid, o in opp.iterrows():
        region = accounts.region[o.account_id]
        out[oid] = dict(name=f"{used[o.account_id]}, {o['product']}", owner=reps[o.rep_id], market=MARKETS.get(region, region),
                        changes=[], closes=[], touched=[], nudge=rng.integers(-2, 3, 4) * 5, careless=rng.random(), step=STEPS[rng.integers(len(STEPS))])
    for oid, at, stage, amount in history(raw).itertuples(index=False):
        if oid not in out or not at <= pd.Timestamp(CURRENT):
            continue
        rows = out[oid]["changes"]
        if rows and rows[-1][1].startswith("Closed"):
            if rows[-1][0] == at:
                rows[-1] = (at, rows[-1][1], round(amount))  # final price, logged on the day it closed
            continue
        rows.append((at, stage, round(amount)))
    for oid, at, close in raw["close_date_history"][["opportunity_id", "effective_at", "close_date"]].itertuples(index=False):
        if oid in out:
            out[oid]["closes"].append((at, close))
    for oid, at in raw["activities"][["opportunity_id", "activity_at"]].itertuples(index=False):
        if oid in out:
            out[oid]["touched"].append(at)
    category = raw["forecast_history"].groupby("opportunity_id").forecast_category.agg(list)
    for oid, d in out.items():
        d["category"] = category[oid]
    return out


def seen_on(d, day):
    """One export row, using only what had happened by that Friday. None if the deal is not in the report."""
    import pandas as pd
    day = pd.Timestamp(day)
    rows = [r for r in d["changes"] if r[0] <= day]
    if not rows:
        return None
    at, stage, amount = rows[-1]
    closed = stage.startswith("Closed")
    if closed and (day - at).days > 30:
        return None  # the report lists deals closed in the last 30 days
    entered = at
    for when, name, _ in reversed(rows):
        if name != stage:
            break
        entered = when
    stays = sum(1 for i, r in enumerate(rows) if not i or r[1] != rows[i - 1][1])
    category = d["category"][min(stays, len(d["category"])) - 1]
    close = [c for w, c in d["closes"] if w <= day][-1]
    # Most reps move a date that has slipped. A few leave it.
    if d["careless"] < 0.9:
        while not closed and close < day:
            close += pd.Timedelta(days=21 + int(d["careless"] * 30))
    order = list(CHANCE)
    chance = CHANCE[stage] if closed else int(np.clip(CHANCE[stage] + d["nudge"][order.index(stage)], 5, 95))
    touched = [t for t in d["touched"] if t <= day]
    lazy = d["careless"] > (0.93 if category == "Commit" else 0.82)
    show = lambda t: f"{t:%d/%m/%Y}"
    return [d["name"], "" if 0.500 < d["careless"] < 0.504 and not closed else d["owner"], d["market"], stage, (day - entered).days,
            f"{amount:,.2f}", "AED", f"{chance}%", "Closed" if stage == "Closed Won" else "Omitted" if closed else category,
            show(at if closed else close), "" if closed or lazy else d["step"], show(max(touched)) if touched else ""]


def export(all_deals, day, repeat=0):
    text = io.StringIO()
    out = csv.writer(text, lineterminator="\r\n")
    out.writerow(HEAD)
    rows = [[oid, *row] for oid, d in all_deals.items() if (row := seen_on(d, day))]
    out.writerows(rows)
    out.writerows([r for r in rows if not r[4].startswith("Closed")][200:200 + repeat])  # a CRM report that joins two objects often repeats rows
    text.write("\r\nConfidential Information - Do Not Distribute\r\n")
    return text.getvalue()


def main():
    all_deals = deals(business())
    FOLDER.mkdir(parents=True, exist_ok=True)
    for day, repeat in ((PREVIOUS, 0), (CURRENT, 2)):
        (FOLDER / f"pipeline-{day}.csv").write_bytes(export(all_deals, day, repeat).encode())
    text = io.StringIO()
    out = csv.writer(text, lineterminator="\n")
    out.writerow(("Opportunity ID", "Billing Country", "Last Modified", "To Stage", "Amount", "Currency"))
    for oid, d in all_deals.items():
        out.writerows((oid, d["market"], f"{at:%Y-%m-%d}", stage, amount, "AED") for at, stage, amount in d["changes"])
    with (FOLDER / "stage-history.csv.gz").open("wb") as f:  # no timestamp inside, so rebuilding gives the same bytes
        with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0, compresslevel=9) as z:
            z.write(text.getvalue().encode())


if __name__ == "__main__":
    main()
