"""Build two matched practice cases for a four-person trial of the app, with an answer key. Plan: docs/pilot.md

  python scripts/make_pilot_cases.py --output build/pilot

Every deal is simulated. The key is worked out from the CSV files with exact fractions and shares no code with the app.
"""
import argparse
import csv
from collections import defaultdict
from datetime import date, datetime
from fractions import Fraction
import io
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_app_demo as demo  # noqa: E402

from revenue_engine import app, outlook  # noqa: E402

SEEDS = {"A": 61001, "B": 61003}  # two draws in which Saudi Arabia has clearly slowed and the caution is open
DEALS = 5800                      # leaves about 300 open deals in the two large markets
MARKETS = ("Saudi Arabia", "United Arab Emirates", "Oman")  # Oman is too small to forecast
OWNERS = {"A": ("Amal", "Bilal", "Carla", "Dev", "Eman", "Farid"), "B": ("Gita", "Hadi", "Iman", "Jude", "Khalid", "Lina")}
STAGES = outlook.DEMO_STAGES.split(",")


def case(name):
    """The deals of one case, with the awkward ones planted. Returns them with a note of what was planted."""
    import pandas as pd
    demo.SEED, demo.DEALS = SEEDS[name], DEALS
    found = {k: d for k, d in demo.deals(demo.business()).items() if d["market"] in MARKETS and d["changes"]}
    reps = {r: OWNERS[name][i % 6] for i, r in enumerate(sorted({d["owner"] for d in found.values()}))}
    deals = {f"{name}{int(k[3:]):06}": {**d, "owner": reps[d["owner"]]} for k, d in found.items()}
    before, now = pd.Timestamp(demo.PREVIOUS), pd.Timestamp(demo.CURRENT)
    late = pd.Timestamp("2026-12-16")
    state = lambda d, day: next((r for r in reversed(d["changes"]) if r[0] <= day), None)
    steady = [k for k, d in deals.items() if d["market"] != "Oman" and state(d, before) and state(d, before) == state(d, now) and state(d, now)[1] in STAGES]
    steady.sort(key=lambda k: -state(deals[k], now)[2])
    planted = {}
    k = planted["bigger but less likely"] = next(k for k in steady if state(deals[k], now)[1] == "Contract")
    deals[k]["changes"].append((late, "Develop", round(state(deals[k], now)[2] * 1.2)))
    k = planted["pushed past 60 days"] = next(k for k in steady if k not in planted.values())
    deals[k]["closes"].append((late, pd.Timestamp("2027-04-15")))
    k = planted["changed owner"] = next(k for k in steady[5:] if k not in planted.values())
    deals[k]["later_owner"] = next(o for o in OWNERS[name] if o != deals[k]["owner"])
    k = planted["disappeared"] = next(k for k in steady[10:] if k not in planted.values())
    deals[k]["gone"] = True
    k = planted["reopened"] = next(k for k, d in deals.items() if state(d, before) and state(d, before)[1] == "Closed Lost" and (before - state(d, before)[0]).days < 21)
    deals[k]["changes"] = [*(r for r in deals[k]["changes"] if r[0] <= before), (late, "Propose", state(deals[k], before)[2])]
    deals[k]["closes"].append((late, pd.Timestamp("2027-01-20")))
    return deals, planted


def files(deals):
    """The two exports and the history, as CSV text. A deal that disappeared was deleted, so the history has lost it too."""
    earlier = demo.export(deals, demo.PREVIOUS)
    left = {k: {**d, "owner": d.get("later_owner", d["owner"])} for k, d in deals.items() if not d.get("gone")}
    later = demo.export(left, demo.CURRENT, repeat=1)
    out = io.StringIO()
    rows = csv.writer(out, lineterminator="\n")
    rows.writerow(("Opportunity ID", "Billing Country", "Last Modified", "To Stage", "Amount", "Currency"))
    for k, d in left.items():
        rows.writerows((k, d["market"], f"{at:%Y-%m-%d}", stage, amount, "AED") for at, stage, amount in d["changes"])
    return earlier, later, out.getvalue()


def rewrite(text, change):
    """The same export with some rows changed. `change` edits the rows, as dicts, in place."""
    table = list(csv.reader(text.splitlines()))
    rows = [dict(zip(table[0], r)) for r in table[1:] if len(r) == len(table[0])]
    change(rows)
    out = io.StringIO()
    w = csv.DictWriter(out, table[0], lineterminator="\r\n")
    w.writeheader()
    w.writerows(rows)
    return out.getvalue()


def extras(later):
    """Three later exports that should not lead to the same briefing."""
    is_open = lambda r: r["Stage"] in STAGES

    def gaps(rows):
        big = sorted((r for r in rows if is_open(r) and r["Billing Country"] != "Oman"), key=lambda r: -float(r["Amount"].replace(",", "")))
        big[3]["Amount"], big[40]["Amount"] = "", "0.00"

    def unclear(rows):
        for r in rows:
            r["Probability (%)"] = str(int(r["Probability (%)"].rstrip("%")) / 100)

    def others(rows):
        for r in rows:
            r["Opportunity ID"] = r["Opportunity ID"][0] + str(int(r["Opportunity ID"][1:]) + 40_000).zfill(6)
    return [rewrite(later, f) for f in (gaps, unclear, others)]


def read(text):
    out = {}
    for r in csv.DictReader(text.splitlines()):
        if r["Stage"]:
            out[r["Opportunity ID"]] = dict(
                r, open=r["Stage"] in STAGES, amount=Fraction(r["Amount"].replace(",", "") or 0), chance=Fraction(r["Probability (%)"].rstrip("%")) / 100,
                close=datetime.strptime(r["Close Date"], "%d/%m/%Y").date())
    return out


def answers(earlier, later):
    """Totals, causes and the urgent list, from the CSV text alone."""
    a, b = read(earlier), read(later)
    worth = lambda d: d["amount"] * d["chance"] if d and d["open"] else Fraction(0)
    causes, effect = defaultdict(Fraction), {}
    for k in {*a, *b}:
        x, y = a.get(k), b.get(k)
        was, now = bool(x and x["open"]), bool(y and y["open"])
        if was and now:
            size = (y["amount"] - x["amount"]) * (x["chance"] + y["chance"]) / 2
            odds = (y["chance"] - x["chance"]) * (x["amount"] + y["amount"]) / 2
            causes["Deal size"] += size
            causes["CRM probability"] += odds
            effect[k] = size + odds
        elif was or now:
            why = (("No longer in the export" if y is None else y["Stage"]) if was else "New" if x is None else "Reopened")
            effect[k] = worth(y) - worth(x)
            causes[why] += effect[k]
    total = lambda side, f: sum((f(d) for d in side.values() if d["open"]), Fraction(0))
    today = date.fromisoformat(demo.CURRENT)
    urgent = [k for k, d in b.items() if d["open"] and (d["close"] < today or (not d["Next Step"] and d["Forecast Category"] in ("Commit", "Best Case")))]
    return {"count": [sum(d["open"] for d in s.values()) for s in (a, b)], "open": [total(s, lambda d: d["amount"]) for s in (a, b)],
            "weighted": [total(s, worth) for s in (a, b)], "causes": dict(causes), "effect": effect,
            "urgent": sorted(urgent, key=lambda k: (-b[k]["amount"], k)), "deals": (a, b)}


def key(name, planted, found, forecast):
    cash = lambda x: f"{float(x):,.2f}"
    a, b = found["deals"]
    lines = [f"# Answer key, case {name}", "", "For the facilitator. Have a second analyst check it against the CSV files before the first session.", "",
             "## 1. Totals", "", "| | Earlier | Later | Change |", "|---|---:|---:|---:|", f"| Open deals | {found['count'][0]} | {found['count'][1]} | {found['count'][1] - found['count'][0]:+} |"]
    lines += [f"| {label}, AED | {cash(x)} | {cash(y)} | {float(y - x):+,.2f} |" for label, (x, y) in (("Open pipeline", found["open"]), ("Weighted pipeline", found["weighted"]))]
    lines += ["", "## 2. What moved the weighted pipeline", "", "| Cause | Effect, AED |", "|---|---:|"]
    lines += [f"| {c} | {float(v):+,.2f} |" for c, v in sorted(found["causes"].items(), key=lambda x: -abs(x[1]))]
    big = sorted(found["effect"], key=lambda k: -abs(found["effect"][k]))[:3]
    lines += ["", "A change in size and probability together is split evenly over both orders. Accept another stated split that adds up.", "",
              "Largest single deals: " + ", ".join(f"{k} ({float(found['effect'][k]):+,.0f})" for k in big) + ".", "", "Planted: " + ", ".join(f"{k} {what}" for what, k in planted.items()) + ".", ""]
    k = planted["changed owner"]
    lines += [f"{k} moved from {a[k]['Opportunity Owner']} to {b[k]['Opportunity Owner']}. It takes {cash(a[k]['amount'] * a[k]['chance'])} of weighted value from one and gives "
              f"{cash(b[k]['amount'] * b[k]['chance'])} to the other. For the company, the move itself changes nothing.", "",
              "## 3. Deals to discuss first", "", f"{len(found['urgent'])} open deals are past their close date, or are Commit or Best Case with no next step. The largest five:", ""]
    lines += [f"- {k}, {b[k]['Opportunity Owner']}, {cash(b[k]['amount'])}, close date {b[k]['close']}, next step: {b[k]['Next Step'] or 'none'}" for k in found["urgent"][:5]]
    lines += ["", "Another choice scores if it names the owner, the evidence and a question that would settle it.", "", "## 4. The next 60 days", "",
              "The amounts are won value from deals open now. They exclude deals not yet created, and are not a commitment.", ""]
    s = forecast["all"]["scenarios"]
    lines += [f"- Normal speed back on {x['normal_from']}: AED {x['forecast']:,}, give or take {forecast['all']['track_record']['usual_miss']:.0%}" for x in (s[1], s[3])]
    lines += [f"- Oman: no estimate should be given. About {forecast['markets']['Oman']['moves']:.0f} deals are expected to move each week, too few to tell.",
              "- A sensible next check: is the CRM up to date in the slow market?", "", "## 5. The three packets", "",
              "- **Packet 1.** One large open deal has a blank amount and another has a typed zero. The blank is unknown, not a cut. Ask for the amount.",
              "- **Packet 2.** Probabilities under a percent heading run from 0 to 1. The scale has to be confirmed.",
              "- **Packet 3.** The count and the total match the history, and no deal ID does. The forecast describes other deals and must not be used."]
    return "\n".join(lines) + "\n"


def build(name, folder):
    deals, planted = case(name)
    earlier, later, history = files(deals)
    folder.mkdir(parents=True)
    (folder / "facilitator").mkdir()
    for file, text in (("earlier.csv", earlier), ("later.csv", later), ("facilitator/stage-history.csv", history),
                       *((f"packet-{i}-later.csv", t) for i, t in enumerate(extras(later), 1))):
        (folder / file).write_bytes(text.encode())
    markets, day = {}, date.fromisoformat(demo.CURRENT)
    events, labels, _ = outlook.read_history(folder / "facilitator/stage-history.csv", outlook.DEMO_STAGES, markets=markets, until=day)
    forecast = {**app.forecasts(events, labels, markets, day), "open": app.open_deals(events, labels, markets, day, outlook.DEMO_STAGES), "currency": "AED"}
    (folder / "with-the-app").mkdir()
    for file, text in (("app", later), *((f"packet-{i}", t) for i, t in enumerate(extras(later), 1))):
        pair = [{"name": "earlier.csv", "date": demo.PREVIOUS, "text": earlier}, {"name": f"{file}.csv", "date": demo.CURRENT, "text": text}]
        (folder / f"with-the-app/{file}.html").write_text(app.page(pair, forecast), encoding="utf-8", newline="\n")
    # What the app's forecast screen says, as a plain table, so both ways of working start from the same facts.
    rows = [("Market", "Expected moves a week", "Speed against normal", "Normal speed returns", "Won value in 60 days, AED")]
    for market, d in {"All": forecast["all"], **forecast["markets"]}.items():
        if d.get("withheld"):
            rows.append((market, d["moves"], "", "", "Not estimated: too few deals"))
        else:
            rows += [(market, d["sensitivity"]["expected_moves_per_week"], f"{d['speed']:.0%}", s["normal_from"] or "not within 60 days", s["forecast"]) for s in d["scenarios"]]
    with (folder / "forecast-table.csv").open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(rows)
    with (folder / "open-deals-in-history.csv").open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([("Opportunity ID", "Stage", "Amount"), *((k, s, f"{v / 100:.2f}") for k, (s, v, _) in forecast["open"]["deals"].items())])
    found = answers(earlier, later)
    (folder / "facilitator/key.md").write_text(key(name, planted, found, forecast), encoding="utf-8", newline="\n")
    return planted, found, forecast


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True, help="New directory")
    parser.add_argument("--case", choices=tuple(SEEDS), nargs="+", default=list(SEEDS))
    a = parser.parse_args(argv)
    if a.output.exists():
        parser.error(f"{a.output} already exists")
    for name in a.case:
        _, found, _ = build(name, a.output / name)
        print(f"Case {name}: {found['count'][1]} open deals")
    print("Keep each facilitator folder away from participants")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
