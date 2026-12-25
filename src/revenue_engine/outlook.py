"""Read a CRM's stage history and report deal speed, the caution, and a 60-day revenue forecast.

  revenue-outlook --demo --output build/outlook
  revenue-outlook --history stage-history.csv --stages "Discovery,Demo,Proposal,Negotiation" --output build/outlook

The file needs one row for every stage or amount change, with a deal ID, stage, date and amount.
Runs offline. Nothing is sent anywhere.
"""
import argparse
import csv
from datetime import date, timedelta
import gzip
import json
from math import exp, factorial
from pathlib import Path
import re

import numpy as np

from .early_warning import CLOSE_AT, OPEN_AT, WINDOW, caution, recent_score, shortfall
from .flow_forecast import (AGES, CALENDAR_PRIOR, FORWARD, HORIZON_WEEKS, LOST, STAGES, WON, flow_model, level, weekly_table)
from .recovery import BACK_IN, scenario_range, scenarios, speed_now, usual_miss

WARM_UP, HISTORY, WATCHED = 8, 40, 26  # weeks: pipeline fills, normal is learned, recent weeks are checked against it
MATURE = 9                             # Fridays until a 60-day forecast can be marked
BATCHED, FEWEST = 0.6, 5               # share of moves in the busiest quarter of weeks that means batches, and moves a week needed to judge
ENOUGH = 10  # deals expected to move each week. Below this only a severe slowdown would show: docs/detection-limits.md
LARGE, FEWEST_LARGE = 0.2, 1             # share of open deals watched as large, and moves a week needed to watch them
DEMO = Path(__file__).resolve().parent / "web/demo-stage-history.csv"
DEMO_STAGES = "Prospect,Develop,Propose,Contract"
NAMES = {"id": ("opportunity id", "deal id", "opportunity", "record id", "hs object id", "id"),
         "stage": ("to stage", "stage", "deal stage", "new value", "stage name"),
         "date": ("last modified", "last modified date", "entered at", "date", "changed on", "edit date", "effective at"),
         "amount": ("amount", "deal amount", "value", "to amount")}
OPTIONAL = {"currency": ("currency", "opportunity currency", "deal currency", "deal currency code", "currencyisocode"),
            "market": ("billing country", "billing country/territory", "country", "market", "region", "territory")}
SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "₹": "INR"}
MARK = r"^(?:[A-Za-z]{3}|[$€£₹])|(?:[A-Za-z]{3}|[$€£₹])$"


MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


class InputError(ValueError):
    """Something in the file or options that the user can fix."""


class BatchError(InputError):
    """Stages were updated in batches, so their dates say nothing about speed."""


def friday(day):
    """The last Friday on or before a day. Every report is made as of a Friday."""
    return day - timedelta(days=(day.weekday() - 4) % 7)


def too_few(data):
    """The one rule for refusing a forecast on a small pipeline. Every way of asking for a forecast uses it."""
    return data["sensitivity"]["expected_moves_per_week"] < ENOUGH


def text_of(path):
    """The text of a CSV saved by a CRM or by Excel, plain or gzipped."""
    raw = Path(path).read_bytes()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    if raw[:2] == b"PK":
        raise InputError(f"{path} is an Excel workbook. Save it as CSV first")
    for encoding in ("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise InputError(f"Cannot read {path}")


def clean(text):
    return re.sub(r"[\s_\-]+", " ", text.strip().lower())


def month_number(name):
    return MONTHS.index(name.lower()) + 1 if name.lower() in MONTHS else 0


def parse_day(text, order):
    """The same formats as isoDate in csv_review.js. A two-digit year is in this century."""
    text = text.strip()
    if m := re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[T ]|$)", text):
        parts = m.groups()
    elif m := re.match(r"(\d{1,2})[-/ ]([A-Za-z]{3})[a-z]*[-/ ,]+(\d{4}|\d{2})(?:[ ,]|$)", text):
        parts = (m[3], month_number(m[2]), m[1])
    elif m := re.match(r"([A-Za-z]{3})[a-z]* (\d{1,2}),? (\d{4})(?:[ ,]|$)", text):
        parts = (m[3], month_number(m[1]), m[2])
    elif m := re.match(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4}|\d{2})(?:[ ,]|$)", text):
        if not order and int(m[1]) <= 12 and int(m[2]) <= 12:
            raise InputError(f"The date {text!r} could be read two ways. Add --date-order dmy or --date-order mdy")
        a, b, y = m.groups()
        parts = (y, b, a) if (order or ("dmy" if int(a) > 12 else "mdy")) == "dmy" else (y, a, b)
    else:
        raise InputError(f"Cannot read the date {text!r}")
    try:
        year, month, day = map(int, parts)
        return date(year + 2000 if year < 100 else year, month, day)
    except ValueError:
        raise InputError(f"{text!r} is not a real date. Check --date-order") from None


def time_of(text):
    """Seconds since midnight when the text ends in a time, else None."""
    m = re.search(r"[T ,](\d{1,2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?\s*([AaPp])?\.?[Mm]?", text.strip())
    if not m:
        return None
    hour = int(m[1]) % 12 + 12 * (m[4] in "Pp") if m[4] else int(m[1])
    return hour * 3600 + int(m[2]) * 60 + int(m[3] or 0)


def in_order(rows, keep):
    """Sort each deal's changes. Within one day the time decides, then the order of the file.

    Many exports put the newest change first. The days show which way the file runs, and rows of the same day follow it.
    `keep` is for rows this module wrote itself, which are already in order.
    """
    last, way = {}, 0
    for deal, day, *_ in rows:
        if deal in last:
            way += (day > last[deal]) - (day < last[deal])
        last[deal] = day
    down = -1 if way < 0 and not keep else 1
    untimed = {(r[0], r[1]) for r in rows if r[2] is None}  # one missing time on a day leaves only the file's order for it
    rows.sort(key=lambda r: (r[0], r[1], 0 if (r[0], r[1]) in untimed else r[2], down * r[3]))


def bare(text):
    """An amount without its spaces and currency."""
    return re.sub(MARK, "", re.sub(r"\s", "", text))


def dotted(texts):
    """Whether amounts such as 50.000 could mean 50 or 50,000. The same rule as `dotted` in csv_review.js."""
    values = [bare(t) for t in texts]
    return (any(re.fullmatch(r"[1-9]\d{0,2}\.\d{3}", v) for v in values)
            and not any(re.fullmatch(r"[\d,]*\.(\d{1,2}|\d{4,})|\d{1,3}(,\d{3})+(\.\d+)?|\d{4,}\.\d{3}", v) for v in values))


def parse_amount(text, decimal=None):
    """None when blank. Accepts 1,200,000.00 with an optional currency code, or 1.200.000,00 when a comma marks the decimals."""
    if not text.strip():
        return None
    s = bare(text)
    if decimal == "comma":
        s = s.translate(str.maketrans(".,", ",."))
    if not re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,13}(?:\.\d+)?", s):
        hint = ". Add --decimal comma if a comma marks the decimals" if decimal is None and re.fullmatch(r"[\d.]+,\d{1,2}", s) else ""
        raise InputError(f"Cannot read the amount {text!r}{hint}")
    return float(s.replace(",", ""))


def currency_of(text):
    """The currency written in or around an amount, such as USD 1,000. None when there is none."""
    m = re.search(r"\d", text) and re.search(MARK, re.sub(r"\s", "", text))  # "TBC" is not a currency
    return m and SYMBOLS.get(m[0], m[0].upper())


def stage_numbers(stages, won, lost):
    """Stage name to position. Join names with + to treat several CRM stages as one."""
    groups = [[clean(n) for n in g.split("+") if n.strip()] for g in stages.split(",") if g.strip()]
    if not 1 <= len(groups) <= STAGES:
        raise InputError(f"Give 1 to {STAGES} open stages in order. Join extra ones with +, for example Demo+Trial")
    out = {}
    # Right-aligned, so the last open stage is always the one next to a win.
    for i, names in enumerate([*groups, [clean(w) for w in won.split(",")], [clean(x) for x in lost.split(",")]]):
        for n in names:
            if n in out:
                raise InputError(f"The stage {n!r} is listed twice")
            out[n] = i + STAGES - len(groups)
    return out, [g.strip() for g in stages.split(",") if g.strip()]


TOTAL = re.compile(r"\s*(grand |sub ?)?totals?\b", re.I)
ENTERED = re.compile(r'\s*(?:date entered\s+"?(?P<label>.+?)"?|hs (?:v2 )?date entered (?P<code>.+?))\s*$', re.I)


def without_titles(rows):
    """Drop the title and filter lines a formatted report puts above its headings, one or two cells to a line, and count them."""
    width = [sum(bool(c.strip()) for c in r) for r in rows[:40]]
    top = next((i for i, w in enumerate(width) if w >= 4), 0)
    top = top if all(w < 3 for w in width[:top]) else 0
    return rows[top:], top


def unfold(rows, where):
    """Turn one row per deal with a "Date entered" column for each stage, as HubSpot exports it, into one row per change."""
    head, found, pipelines = rows[0], [], set()
    for i, name in enumerate(head):
        if m := ENTERED.match(name.replace("_", " ")):
            stage = m["label"] or m["code"]
            if m["label"] and (p := re.match(r"(.+?)\s*\((.+)\)$", stage)):
                stage, pipeline = p[1], p[2]
                if any(len(r) > i and r[i].strip() for r in rows[1:]):
                    pipelines.add(pipeline)
            known = {n.replace(" ", ""): n for n in where}
            stage = known.get(clean(stage).replace(" ", ""), stage)
            found.append((where.get(stage, STAGES + 2), i, stage))
    if len(found) < 2:
        return rows, None
    if len(pipelines) > 1:
        raise InputError(f"The file holds {len(pipelines)} pipelines ({', '.join(sorted(pipelines))}). Export one at a time")
    dates, taken = {i for _, i, _ in found}, {clean(n) for n in NAMES["stage"] + NAMES["date"]}
    keep = [i for i, h in enumerate(head) if i not in dates and clean(h) not in taken and clean(h) != "dealstage"]
    out, empty = [["Stage", "Date", *(head[i] for i in keep)]], 0
    for r in rows[1:]:
        r = r + [""] * (len(head) - len(r))
        moves = [[stage, r[i], *(r[k] for k in keep)] for _, i, stage in sorted(found) if r[i].strip()]
        empty += not moves and any(c.strip() for c in r)
        out += moves
    return out, empty


def read_history(path, stages, won="Closed Won", lost="Closed Lost", order=None, columns=None, markets=None, decimal=None, until=None):
    """Return events sorted by deal and date, plus counts of anything assumed or left out.

    Pass a dict as `markets` to have it filled with each deal's latest market, when the file has that column. A market
    recorded after `until` is ignored, because nobody knew it then.
    """
    where, labels = stage_numbers(stages, won, lost)
    text = text_of(path)
    first = next((line for line in text.splitlines() if re.search(r"[,;\t]", line)), "")
    table, titles = without_titles(list(csv.reader(text.splitlines(), delimiter=max(",;\t", key=first.count))))
    if not table or not table[0]:
        raise InputError("The file is empty")
    table, undated = unfold(table, where)
    head, reader = table[0], table[1:]
    seen = [clean(h) for h in head]
    at = {}
    for key, options in NAMES.items():
        wanted = [clean(columns[key])] if columns and key in columns else options
        hit = next((seen.index(n) for n in wanted if n in seen), None)
        if hit is None:
            raise InputError(f"No {key} column found. Name it with --columns {key}=\"Your column\". The file has: {', '.join(head)}")
        at[key] = hit
    for key, options in OPTIONAL.items():
        wanted = [clean(columns[key])] if columns and key in columns else options
        at[key] = next((seen.index(n) for n in wanted if n in seen), None)
        if columns and key in columns and at[key] is None:
            raise InputError(f"No column called {columns[key]!r}. The file has: {', '.join(head)}")
    needed, money_in, place = max(at[k] for k in NAMES), set(), []
    if not decimal and dotted([r[at["amount"]] for r in reader if len(r) > needed]):
        raise InputError("An amount such as 50.000 could mean 50 or 50,000. Add --decimal dot for 50, or --decimal comma for 50,000")
    rows, unknown, notes = [], {}, {"rows": 0, "short_rows": 0, "blank_amounts": 0, "reopened": 0, "changes_after_closing": 0}
    for line, r in enumerate(reader, titles + 2):
        if not any(c.strip() for c in r):
            continue
        if len(r) <= needed or not r[at["id"]].strip() or (TOTAL.match(r[at["id"]]) and not r[at["stage"]].strip()):
            notes["short_rows"] += 1  # report footers
            continue
        name = clean(r[at["stage"]])
        if name not in where:
            unknown[r[at["stage"]].strip()] = unknown.get(r[at["stage"]].strip(), 0) + 1
            continue
        try:
            rows.append((r[at["id"]].strip(), parse_day(r[at["date"]], order), time_of(r[at["date"]]), line, where[name],
                         parse_amount(r[at["amount"]], decimal)))
        except InputError as e:
            spot = f"Line {line}" if undated is None else f"Deal {r[at['id']].strip()}"
            raise InputError(f"{spot}: {e}") from None
        notes["rows"] += 1
        money_in.add(currency_of(r[at["amount"]]))
        if at["currency"] is not None and len(r) > at["currency"]:
            money_in.add(r[at["currency"]].strip().upper())
        if markets is not None and at["market"] is not None and len(r) > at["market"]:
            place.append((rows[-1][1], line, rows[-1][0], r[at["market"]].strip() or "No market"))
    if unknown:
        raise InputError("These stages are not in --stages, --won or --lost: " + ", ".join(sorted(unknown)))
    if not rows:
        raise InputError("No usable rows")
    money_in -= {None, ""}
    if len(money_in) > 1:
        raise InputError(f"The file mixes currencies ({', '.join(sorted(money_in))}). Export one currency, or a converted amount")
    notes["currency"] = next(iter(money_in), None)
    if undated is not None:
        notes.update(latest_amounts=len({r[0] for r in rows}), no_stage_dates=undated)
    moved = set()
    for day, _, deal, market in sorted(place):
        if until is None or day <= until:
            if markets.get(deal, market) != market:
                moved.add(deal)
            markets[deal] = market
    if moved:
        notes["market_changes"] = len(moved)
    in_order(rows, undated is not None)
    events, last, closed, amount, name, stay = [], None, False, 0.0, None, 1
    for deal, day, _, _, stage, value in rows:
        if deal != last:
            last, closed, amount, name, stay = deal, False, 0.0, deal, 1
        if closed and stage < WON and events[-1][2] == LOST:
            # A lost deal that comes back is a new stay, so a later win counts. The loss still happened.
            notes["reopened"] += 1
            closed, stay = False, stay + 1
            name = f"{deal} (reopened, stay {stay})"
            if markets is not None and deal in markets:
                markets[name] = markets[deal]
        if closed:
            if day == events[-1][1] and stage == events[-1][2] and value is not None:
                amount = value  # the final price, logged on the day the deal closed
                events[-1] = (*events[-1][:3], amount)
            else:
                notes["changes_after_closing"] += 1
            continue
        if value is None:
            notes["blank_amounts"] += 1
        else:
            amount = value
        closed = stage >= WON
        events.append((name, day, stage, amount))
    return events, labels, notes


def weekly(events, last):
    """Counts, values and moves by stage and weeks in stage for every Friday up to `last`."""
    begin = min(e[1] for e in events)
    n = (last - begin).days // 7 + 1 - WARM_UP
    if n < HISTORY + WATCHED:
        need = WARM_UP + HISTORY + WATCHED
        raise InputError(f"Need at least {need} weeks of history before {last}. This file has {max(0, n + WARM_UP)}")
    start = last - timedelta(weeks=n - 1)
    opened, value = np.zeros((n, STAGES, AGES)), np.zeros((n, STAGES, AGES))
    flows, before, final, wins = np.zeros((n, STAGES, AGES, STAGES + 2)), np.zeros(n), np.zeros(n), []
    deals, stays = {}, []
    for deal, day, stage, amount in events:
        deals.setdefault(deal, []).append(((day - start).days, stage, amount))
    for changes in deals.values():
        closed = next((c for c in changes if c[1] >= WON), None)
        since, stage, amount, i = None, None, 0.0, 0
        first = max(0, -(-changes[0][0] // 7))
        held = None  # the deal's cell and value on the Friday before
        fridays = []
        for t in range(first, n):
            while i < len(changes) and changes[i][0] <= 7 * t:
                if changes[i][1] != stage:
                    since, stage = changes[i][0], changes[i][1]
                amount = changes[i][2]
                i += 1
            if held:
                flows[t - 1][held[0]][stage] += 1
                stays.append((t - 1, *held[0], stage, held[1]))
                if stage == WON:
                    before[t] += held[1]
                    final[t] += amount
            if stage >= WON:
                break
            cell = stage, min((7 * t - since) // 7, AGES - 1)
            opened[t][cell] += 1
            value[t][cell] += amount
            held = cell, amount
            fridays.append(t)
        if closed and closed[1] == WON:
            wins.append((closed[0], closed[2], fridays))
    actual = np.zeros(n)
    for day, amount, fridays in wins:
        for t in fridays:
            if day <= 7 * t + 60:
                actual[t] += amount
    return dict(start=start, open=opened, value=value, flows=flows, won_before=before, won_final=final, actual=actual,
                stays=np.array(stays, float).reshape(-1, 5))


def largest(f, first):
    """The same weekly counts for large deals only, and the size that makes a deal large.

    Large means the top fifth of open deals, by value, over the history before week `first`. None when values are
    too alike to pick out a fifth, or when large deals hardly ever move.
    """
    past = f["stays"][f["stays"][:, 0] < first - 1]
    if not len(past):
        return None
    cut = float(np.quantile(past[:, 4], 1 - LARGE))
    if cut <= 0 or (past[:, 4] >= cut).mean() > 1.5 * LARGE:
        return None
    flows = np.zeros_like(f["flows"])
    big = f["stays"][f["stays"][:, 4] >= cut, :4].astype(int)
    np.add.at(flows, tuple(big.T), 1)
    moved = float((flows[:first - 1] * FORWARD[None, :, None, :]).sum()) / (first - 1)
    return None if moved < FEWEST_LARGE else (dict(open=flows.sum(3), flows=flows), cut)


def batches(flows, weeks=52):
    """Share of moves between open stages that fall in the busiest quarter of recent weeks.

    About a third when stages are logged as they change, and nearly all when a team catches up once a month.
    None when there are too few moves to tell.
    """
    moved = flows[-weeks - 1:-1, ..., :STAGES].sum(2)
    per_week = np.sort((moved.sum((1, 2)) - np.einsum("tss->t", moved)))[::-1]
    return float(per_week[:len(per_week) // 4].sum() / per_week.sum()) if per_week.mean() >= FEWEST else None


def quarter_week(day):
    """Full weeks since the last quarter ended, up to 12."""
    first = date(day.year, 3 * ((day.month - 1) // 3) + 1, 1)
    return min(((day - first).days + 1) // 7, 12)


def signal(f, first, quarter):
    """Moves seen and expected each week, and the state of the caution on every watched Friday."""
    opened, flows = f["open"], f["flows"]
    label = np.asarray([quarter[min(t + 1, len(quarter) - 1)] for t in range(len(quarter))])
    table = weekly_table(flows[:first - 1].sum(0))
    chance = np.stack([(table * FORWARD[:, None, :]).sum(-1), table[..., LOST]])
    by_stage = (opened * chance[0]).sum(2)
    expected = np.stack([(opened * c).sum((1, 2)) for c in chance])
    variance = (opened * chance[0] * (1 - chance[0])).sum((1, 2))
    seen_by_stage = (flows * FORWARD[None, :, None, :]).sum((2, 3))
    seen = np.stack([seen_by_stage.sum(1), flows[..., LOST].sum((1, 2))])
    for q in np.unique(label):
        used = np.flatnonzero(label[:first - 1] == q)
        factor = (seen[:, used].sum(1) + CALENDAR_PRIOR) / (expected[:, used].sum(1) + CALENDAR_PRIOR)
        expected[:, label == q] *= factor[:, None]
        variance[label == q] *= factor[0]
        by_stage[label == q] *= factor[0]
    if (expected[0, :-1] <= 0).any() or (variance[:-1] <= 0).any():
        raise InputError("Some weeks have no open deals that could move, so speed cannot be measured")
    z = [shortfall(*r) for r in zip(seen[0, :-1], expected[0, :-1], variance[:-1])]
    spread = max(1.0, float(np.std(z[:first - 1], ddof=1)))
    state = caution(recent_score([v / spread for v in z[first - 1:]], WINDOW), OPEN_AT, CLOSE_AT)
    return dict(table=table, seen=seen, expected=expected, variance=variance, spread=spread, state=state,
                seen_by_stage=seen_by_stage, expected_by_stage=by_stage)


def signing(seen, expected, t):
    """Has the last stage, the one that ends in a win, slowed far more than the stages before it? Four weeks up to week `t`.

    One overall speed hides this, and wins then fall below the forecasts. "Far more" means half their speed or less, and
    fewer moves than chance would give at their speed 99 times in 100.
    """
    moved, normal = seen[t - WINDOW:t].sum(0), expected[t - WINDOW:t].sum(0)
    if normal[:-1].sum() < WINDOW or normal[-1] < WINDOW:
        return None  # one open stage, or too few deals to say
    others, mean = moved[:-1].sum() / normal[:-1].sum(), moved[:-1].sum() / normal[:-1].sum() * normal[-1]
    chance = exp(-mean) * sum(mean ** k / factorial(k) for k in range(int(moved[-1]) + 1)) if mean < 100 else 0.0
    stopped = moved[-1] <= 0.5 * mean and chance < 0.01
    return {"stopped": bool(stopped), "moved": int(moved[-1]), "expected": round(float(normal[-1]), 1), "others": round(float(others), 4)}


def large_deals(f, first, quarter):
    """Watch the largest deals on their own, by the rule used for all deals. None when that is not possible."""
    found = largest(f, first)
    if not found:
        return None
    try:
        s = signal(found[0], first, quarter)
    except InputError:
        return None
    t = len(quarter) - 1
    seen, expected = float(s["seen"][0, t - WINDOW:t].sum()), float(s["expected"][0, t - WINDOW:t].sum())
    return {"from": round(found[1]), "caution": bool(s["state"][-1]), "moved": int(seen), "expected": round(expected, 1),
            "speed": round(seen / expected, 4)}


def outlook(events, labels, as_of=None):
    """Everything the report shows, as plain numbers."""
    newest = max(e[1] for e in events)
    as_of = as_of or newest
    last = friday(as_of)
    if last > newest + timedelta(days=7):
        raise InputError(f"The file ends on {newest}. Reporting for {last} would read the missing weeks as a standstill")
    events = [e for e in events if e[1] <= last]
    if not events:
        raise InputError("Nothing in the file is dated on or before that Friday")
    f = weekly(events, last)
    share = batches(f["flows"])
    if share is not None and share > BATCHED:
        raise BatchError(f"{100 * share:.0f}% of stage changes in the last year fall in a quarter of the weeks. The stages look updated in batches, "
                         "so their dates cannot show how fast deals move. Use a history that records the day each stage really changed")
    n = len(f["open"])
    first = n - WATCHED
    days = [f["start"] + timedelta(weeks=t) for t in range(n)]
    quarter = [quarter_week(d) for d in days]
    s = signal(f, first, quarter)
    if f["won_before"][:first].sum() <= 0 or f["won_final"][:first].sum() <= 0:
        raise InputError(f"No deal was won for an amount in the first {first} weeks of the history, so there is nothing to learn a forecast from. "
                         "Check the stage name given to --won")
    live = flow_model(f["open"], f["value"], f["flows"], f["won_before"], f["won_final"], first, calendar=quarter)
    scale = level(f["value"], f["actual"], s["table"], first)
    for x in live:
        x["forecast"] *= scale
    t, now = n - 1, live[-1]
    done = range(first, n - MATURE)
    made, actual = [live[i - first]["forecast"] for i in done], [float(f["actual"][i]) for i in done]
    radius = sorted(abs(a - m) for a, m in zip(actual, made))[-(-(len(made) + 1) * 4 // 5) - 1]
    speeds = [speed_now(s["seen"][k, :t], s["expected"][k, :t]) for k in (0, 1)]
    paths = scenarios(s["table"], f["value"][t], *speeds, now["price"] * scale)
    miss = usual_miss(made, actual)
    low, high = scenario_range(paths, miss)
    state = s["state"]
    since = None
    if state[-1]:
        k = len(state) - 1
        while k and state[k - 1]:
            k -= 1
        since = days[first + k].isoformat()
    recent = slice(t - 4, t)
    per_week = float(s["expected"][0, recent].mean())
    calm = float(s["variance"][recent].sum() / s["expected"][0, recent].sum())
    offset = STAGES - len(labels)
    return {
        "as_of": last.isoformat(), "until": (last + timedelta(days=60)).isoformat(), "newest_change": newest.isoformat(),
        "open_deals": int(f["open"][t].sum()), "open_value": round(float(f["value"][t].sum())),
        "caution": bool(state[-1]), "caution_since": since, "large_deals": large_deals(f, first, quarter),
        "signing": signing(s["seen_by_stage"][:, offset:], s["expected_by_stage"][:, offset:], t),
        "speed": round(float(speeds[0]), 4), "loss_speed": round(float(speeds[1]), 4), "price": round(float(now["price"]), 4), "level": round(scale, 4),
        "closes_at": round(float(f["won_final"].sum() / f["won_before"].sum()), 4),  # of the amount recorded the Friday before
        "forecast": {"point": round(now["forecast"]), "low": round(max(0, now["forecast"] - radius)), "high": round(now["forecast"] + radius)},
        "scenarios": [{"weeks": b, "normal_from": None if b is None else (last + timedelta(weeks=b)).isoformat(), "forecast": round(p)}
                      for b, p in zip(BACK_IN, paths)],
        "scenario_range": {"low": round(low), "high": round(high)},
        "track_record": {"forecasts": len(made), "usual_miss": round(miss, 4),
                         "average_error": round(sum(abs(a - m) for a, m in zip(actual, made)) / max(sum(actual), 1e-9), 4),
                         "weeks": [{"friday": days[i].isoformat(), "forecast": round(m), "actual": round(a)} for i, m, a in zip(done, made, actual)]},
        "weekly_speed": [{"friday": days[i].isoformat(), "moved": int(s["seen"][0, i - 1]), "expected": round(float(s["expected"][0, i - 1]), 2),
                          "caution": bool(state[i - first])} for i in range(first, n)],
        "stages": [{"name": labels[j - offset], "open": int(f["open"][t, j].sum()), "moved": int(s["seen_by_stage"][recent, j].sum()),
                    "expected": round(float(s["expected_by_stage"][recent, j].sum()), 1)} for j in range(offset, STAGES)],
        # Speed at which four weeks of shortfall would, on average, just reach the opening level.
        "sensitivity": {"expected_moves_per_week": round(per_week, 1),
                        "speed_noticed": round(max(0.0, 1 - OPEN_AT * s["spread"] / WINDOW ** 0.5 * (calm / per_week) ** 0.5), 4)},
        "history_weeks": first, "horizon_weeks": round(HORIZON_WEEKS, 2),
    }


def main(argv=None):
    from .outlook_html import render
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="Use the simulated example")
    source.add_argument("--history", type=Path, help="CSV with one row per stage or amount change")
    parser.add_argument("--stages", help="Open stages in order, separated by commas. Join names with + to merge them")
    parser.add_argument("--won", default="Closed Won")
    parser.add_argument("--lost", default="Closed Lost", help="Separate several names with commas")
    parser.add_argument("--date-order", choices=("dmy", "mdy"), help="Needed for dates such as 03/04/2026")
    parser.add_argument("--decimal", choices=("dot", "comma"), help="Needed when every amount looks like 50.000")
    parser.add_argument("--columns", nargs="+", default=[], metavar="FIELD=NAME", help="For example id=\"Deal Ref\" date=\"Changed\"")
    parser.add_argument("--as-of", type=date.fromisoformat, help="Report as of the last Friday on or before this date")
    parser.add_argument("--currency", help="Taken from the file when it names one. Otherwise AED")
    parser.add_argument("--output", type=Path, required=True, help="New directory")
    a = parser.parse_args(argv)
    try:
        columns = dict(c.split("=", 1) for c in a.columns if "=" in c)
        if len(columns) != len(a.columns) or set(columns) - set(NAMES) - set(OPTIONAL):
            raise InputError("--columns takes " + ", ".join(f"{k}=NAME" for k in (*NAMES, *OPTIONAL)))
        if a.history and not a.stages:
            raise InputError("List your open stages in order with --stages")
        events, labels, notes = read_history(a.history or DEMO, a.stages or DEMO_STAGES, a.won, a.lost, a.date_order, columns, decimal=a.decimal)
        found, asked = notes.pop("currency"), (a.currency or "").upper()
        if found and asked and found != asked:
            raise InputError(f"The file is in {found} but --currency says {asked}")
        data = outlook(events, labels, a.as_of)
        if too_few(data):
            raise InputError(f"About {data['sensitivity']['expected_moves_per_week']:.0f} deals are expected to move forward each week. "
                             f"A forecast needs about {ENOUGH}, because at this size a normal quiet fortnight looks like a slowdown")
        data.update(currency=found or asked or "AED", simulated=a.demo, notes=notes)
        page = render(data)
        a.output.mkdir(parents=True, exist_ok=False)
        (a.output / "outlook.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        (a.output / "outlook.html").write_text(page, encoding="utf-8")
    except (OSError, ValueError, csv.Error) as e:
        parser.error(str(e))
    print("Saved", a.output / "outlook.html")
    print(f"Deals are moving at {100 * data['speed']:.0f}% of normal.", "Caution is open." if data["caution"] else "No caution.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
