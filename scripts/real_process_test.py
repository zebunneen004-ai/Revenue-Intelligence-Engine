"""Test pace adjustment on a real process: BPI Challenge 2017 loan applications.

Download "BPI Challenge 2017.xes.gz" from https://data.4tu.nl/articles/_/12696884/1, then run
  python scripts/real_process_test.py --log "BPI Challenge 2017.xes.gz" --output build/loans.csv
Recalculate the published results from the archived weekly totals, without the log:
  python scripts/real_process_test.py --weekly results/real_process/weekly.csv
"""
import argparse
import csv
from datetime import date, timedelta
import gzip
from hashlib import md5
import json
from pathlib import Path
from random import Random
from statistics import mean, stdev

MD5 = "10b37a2f78e870d78406198403ff13d2"
STAGES = {"A_Create Application": 0, "A_Submitted": 0, "A_Concept": 0, "A_Accepted": 0,
          "A_Complete": 1, "A_Incomplete": 2, "A_Validating": 3}
WON, LOST = "A_Pending", ("A_Denied", "A_Cancelled")
HORIZON, LAG = timedelta(days=30), 5  # 30 days take five Fridays to elapse
GOALS = ("Car", "Home improvement", "Existing loan takeover", "Other, see explanation")
SPLIT = dict(first=date(2016, 2, 5), monitor=date(2016, 7, 1), last=date(2016, 12, 30))
PRACTICE = dict(first=date(2016, 2, 5), monitor=date(2016, 4, 22), last=date(2016, 5, 27))
FIELDS = ("group", "phase", "friday", "open_last_week", "progressed", "expected", "variance", "forecast_eur", "actual_eur")
PACE_WINDOW, BLOCK = 8, 5


def read_log(path, before=None):
    """Return applications as (goal, requested amount, stage events, offers, accepted offer)."""
    from xml.etree.ElementTree import iterparse
    if md5(Path(path).read_bytes()).hexdigest() != MD5:
        raise ValueError("This is not the published BPI Challenge 2017 file")
    deals = []
    with gzip.open(path, "rb") as f:
        for _, node in iterparse(f):
            if node.tag.rpartition("}")[2] != "trace":
                continue
            info = {x.get("key"): x.get("value") for x in node if x.get("key")}
            stages, offers, accepted = [], {}, None
            for event in node:
                if event.tag.rpartition("}")[2] != "event":
                    continue
                e = {x.get("key"): x.get("value") for x in event}
                name, day = e["concept:name"], date.fromisoformat(e["time:timestamp"][:10])
                if before and day >= before:
                    continue
                if name in STAGES or name == WON or name in LOST:
                    stages.append((day, name))
                elif name == "O_Create Offer":
                    offers[e["EventID"]] = (day, float(e["OfferedAmount"]))
                elif name == "O_Accepted":
                    accepted = e["OfferID"]
            node.clear()
            if stages:
                deals.append((info["LoanGoal"], float(info["RequestedAmount"]), stages, offers, accepted))
    return deals


def state(deal, day):
    """Stage, days in stage and value as known at the end of a day. None if not open."""
    goal, requested, stages, offers, _ = deal
    current = since = None
    for when, name in stages:
        if when > day:
            break
        if name == WON or name in LOST:
            return None
        if STAGES[name] != current:
            current, since = STAGES[name], when
    if current is None:
        return None
    known = [amount for when, amount in offers.values() if when <= day]
    return current, (day - since).days, known[-1] if known else requested


def outcome(deal):
    """Date won and the accepted offer's value, or (None, 0)."""
    won = next((when for when, name in deal[2] if name == WON), None)
    if won is None:
        return None, 0.0
    if deal[4] not in deal[3]:
        raise ValueError("A won application has no accepted offer")
    return won, deal[3][deal[4]][1]


def advanced(deal, stage, day):
    """Was the deal in a later stage, or won, by the end of this day?"""
    last = None
    for when, name in deal[2]:
        if when > day:
            break
        last = 4 if name == WON else -1 if name in LOST else STAGES[name]
    return last is not None and last > stage


def weekly_totals(deals, group, split):
    fridays = []
    day = split["first"]
    while day <= split["last"]:
        fridays.append(day)
        day += timedelta(weeks=1)
    results = [outcome(d) for d in deals]
    snaps = {}
    for f in fridays:
        snaps[f] = [(i, *s) for i, d in enumerate(deals) if (s := state(d, f))]
    band = lambda age: sum(age > b for b in (6, 13, 27, 55))
    pays = lambda i, f: results[i][0] is not None and results[i][0] <= f + HORIZON

    # Win rates by stage, from snapshots whose 30 days had elapsed before monitoring starts.
    wins = {}
    for f in fridays:
        if f + HORIZON < split["monitor"]:
            for i, stage, _, _ in snaps[f]:
                w = wins.setdefault(stage, [0, 0])
                w[0] += pays(i, f)
                w[1] += 1
    moves, cells, base = {}, {}, {}
    for a, b in zip(fridays, fridays[1:]):
        moves[b] = [(stage, band(age), advanced(deals[i], stage, b)) for i, stage, age, _ in snaps[a]]
        if b < split["monitor"]:
            for stage, age, moved in moves[b]:
                for table, key in ((cells, (stage, age)), (base, stage)):
                    t = table.setdefault(key, [0, 0])
                    t[0] += moved
                    t[1] += 1
    rows = []
    for f in fridays[1:]:
        p = []
        for stage, age, _ in moves[f]:
            y, n = cells.get((stage, age), (0, 0))
            p.append((y + 10 * base[stage][0] / base[stage][1]) / (n + 10))
        point = actual = ""
        if f >= split["monitor"]:
            point = round(sum(value * wins[stage][0] / wins[stage][1] for _, stage, _, value in snaps[f]))
            actual = round(sum(results[i][1] for i, *_ in snaps[f] if pays(i, f)))
        rows.append((group, "monitor" if f >= split["monitor"] else "history", f.isoformat(), len(p),
                     sum(m for *_, m in moves[f]), f"{sum(p):.6f}", f"{sum(x * (1 - x) for x in p):.6f}", point, actual))
    return rows


def evaluate(rows):
    """Apply the frozen early warning rule and compare three forecasts."""
    from revenue_engine.early_warning import CLOSE_AT, OPEN_AT, WINDOW, caution, openings, pace, recent_score, shortfall
    out = {}
    for group in dict.fromkeys(r["group"] for r in rows):
        mine = [r for r in rows if r["group"] == group]
        z = {phase: [shortfall(int(r["progressed"]), float(r["expected"]), float(r["variance"]))
                     for r in mine if r["phase"] == phase] for phase in ("history", "monitor")}
        spread = max(1.0, stdev(z["history"]))  # weekly noise in this process beyond independent deals
        watch = [r for r in mine if r["phase"] == "monitor"]
        forecast, actual = ([float(r[k]) for r in watch] for k in ("forecast_eur", "actual_eur"))
        speed = pace([int(r["progressed"]) for r in watch], [float(r["expected"]) for r in watch], PACE_WINDOW)
        flags = caution(recent_score([v / spread for v in z["monitor"]], WINDOW), OPEN_AT, CLOSE_AT)
        rescale = []
        for i in range(len(watch)):
            done = slice(max(0, i - LAG + 1 - PACE_WINDOW), max(0, i - LAG + 1))
            rescale.append(sum(actual[done]) / sum(forecast[done]) if actual[done] else 1.0)
        models = {"original": forecast, "pace_adjusted": [f * s for f, s in zip(forecast, speed)],
                  "adjusted_during_caution": [f * s if on else f for f, s, on in zip(forecast, speed, flags)],
                  "rescaled_by_results": [f * s for f, s in zip(forecast, rescale)]}
        errors = {k: [abs(f - a) for f, a in zip(v, actual)] for k, v in models.items()}
        change = lambda k, weeks: sum(errors[k][i] for i in weeks) / sum(errors["original"][i] for i in weeks) - 1
        rng, n, draws = Random(2026), len(watch), []
        for _ in range(2000):
            weeks = [s + j for s in rng.choices(range(n - BLOCK + 1), k=n // BLOCK + 1) for j in range(BLOCK)][:n]
            draws.append(change("pace_adjusted", weeks))
        draws.sort()
        value = change("pace_adjusted", range(n))
        out[group] = {
            "weeks": n, "average_open": round(mean(int(r["open_last_week"]) for r in watch)),
            "noise_multiplier": round(spread, 3), "average_pace": round(mean(speed), 4),
            "error": {k: round(sum(e) / sum(actual), 4) for k, e in errors.items()},
            "bias": {k: round(sum(v) / sum(actual) - 1, 4) for k, v in models.items()},
            "error_change_pace_adjusted": round(value, 4),
            "interval_95": [round(draws[49], 4), round(draws[1949], 4)],
            "verdict": "supports" if value <= -0.05 else "hurts" if value > 0.05 else "no material difference",
            "cautions_opened": len(openings(flags)), "weeks_under_caution": sum(flags)}
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--log", type=Path)
    source.add_argument("--weekly", type=Path)
    parser.add_argument("--practice", action="store_true", help="Use only events before 1 July 2016")
    parser.add_argument("--output", type=Path, help="Where to save weekly totals")
    a = parser.parse_args(argv)
    if a.log:
        split = PRACTICE if a.practice else SPLIT
        deals = read_log(a.log, date(2016, 7, 1) if a.practice else None)
        table = weekly_totals(deals, "All", split)
        for goal in GOALS:
            table += weekly_totals([d for d in deals if d[0] == goal], goal, split)
        rows = [dict(zip(FIELDS, map(str, r))) for r in table]
        if a.output:
            a.output.parent.mkdir(parents=True, exist_ok=True)
            with a.output.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, FIELDS, lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
    else:
        with a.weekly.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f, strict=True))
    print(json.dumps(evaluate(rows), indent=2))


if __name__ == "__main__":
    main()
