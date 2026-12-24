"""Build the Revenue Intelligence app: one offline page with five screens that share the same deals.

  revenue-app --demo --output build/app.html
  revenue-app --previous last-week.csv --current this-week.csv --dates 2026-12-11 2026-12-18 \\
      --history stage-history.csv --stages "Discovery,Demo,Proposal,Negotiation" --output build/app.html

The two exports show what changed, which deals to check and what is missing from the data.
The history adds the forecast and the early warning. It needs at least 74 weeks.
Nothing is sent anywhere. The saved page contains your deals, so treat it like the exports.
"""
import argparse
import base64
import csv
from datetime import date
import io
import json
from pathlib import Path
import re

from .outlook import (DEMO_STAGES, ENOUGH, NAMES, OPTIONAL, WON, STAGES, BatchError, InputError, outlook, read_history,
                      stage_numbers, text_of, too_few, without_titles)

WEB = Path(__file__).with_name("web")
DEMO = WEB / "demo"
DATES = ("2026-12-11", "2026-12-18")


def forecasts(events, labels, markets, as_of):
    """The same outlook for the whole business and for each market. A small market gets a reason, not a number."""
    def one(rows):
        try:
            data = outlook(rows, labels, as_of)
        except InputError as e:
            return {"withheld": "batches" if isinstance(e, BatchError) else "history", "reason": str(e)}
        if too_few(data):
            return {"withheld": "small", "moves": data["sensitivity"]["expected_moves_per_week"], "needed": ENOUGH,
                    **{k: data[k] for k in ("as_of", "open_deals", "open_value")}}
        return data
    groups = {}
    for e in events:
        if e[0] in markets:
            groups.setdefault(markets[e[0]], []).append(e)
    return {"all": one(events), "markets": {m: one(rows) for m, rows in sorted(groups.items())}, "stages": labels}


def open_deals(events, labels, markets, as_of, stages, won="Closed Won", lost="Closed Lost"):
    """Each deal the history has open on the day of the later export, so the page can match the two by ID.

    That day, not the forecast's Friday, because changes in between are not a disagreement.
    """
    names = stage_numbers(stages, won, lost)[0]
    state = {deal: (stage, amount) for deal, day, stage, amount in events if day <= as_of}
    first = STAGES - len(labels)
    return {"as_of": as_of.isoformat(), "newest": max(e[1] for e in events).isoformat(), "stages": {n: labels[i - first] for n, i in names.items() if i < WON},
            "deals": {re.sub(r" \(reopened, stay \d+\)$", "", deal): [labels[stage - first], round(amount * 100), markets.get(deal)]
                      for deal, (stage, amount) in state.items() if stage < WON}}


def page_columns():
    """The headings the page looks for, by field, read from its own lists. The second value says which fields it cannot do without."""
    code = "".join((WEB / n).read_text(encoding="utf-8") for n in ("csv_review.js", "app/core.js"))
    found = re.findall(r'key: "(\w+)",\s*label: "[^"]*",(\s*required: true,)?\s*names: \[(.*?)\]', code, re.S)
    return {k: set(re.findall(r'"([^"]+)"', names)) for k, _, names in found}, {k for k, must, _ in found if must}


def without_unused(text, keep=()):
    """Blank every value the page would not read, so a saved page holds no more than it needs. Returns the text and those headings.

    Headings stay, so the page can still say what the file had. When a needed column has an unusual heading the user must
    choose it in the page, so then nothing is blanked.
    """
    text = text.lstrip("\ufeff")
    first = next((line for line in text.splitlines() if re.search(r"[,;\t]", line)), "")
    rows = [r for r in csv.reader(io.StringIO(text, newline=""), delimiter=max(",;\t", key=first.count)) if any(c.strip() for c in r)]
    body, _ = without_titles(rows)
    fields, needed = page_columns()
    heads = [re.sub(r"[_\s]+", " ", h.lower()).strip() for h in body[0]] if body else []
    known = set().union(*fields.values())
    unused = {i for i, h in enumerate(heads) if h and h not in known and body[0][i].strip() not in keep}
    if not unused or any(fields[k].isdisjoint(heads) for k in needed):
        return text, []
    for r in body[1:]:
        r[:] = ["" if i in unused else c for i, c in enumerate(r)]
    out = io.StringIO(newline="")
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue(), [body[0][i].strip() for i in sorted(unused)]


def page(files=None, forecast=None, simulated=False):
    """One self-contained page. `files` is two dicts with name, date and CSV text, or None to start empty."""
    embed = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    read = lambda name: (WEB / name).read_text(encoding="utf-8")
    code = "\n".join(read(n) for n in ("csv_review.js", "app/core.js", "app/ui.js"))
    if "</script" in code.lower():
        raise ValueError("The code cannot be embedded safely")
    parts = {"__CSS__": read("app/app.css"), "__FONT__": base64.b64encode((WEB / "app/archivo.woff2").read_bytes()).decode(),
             "__DATA__": embed({"files": files, "forecast": forecast, "simulated": simulated}), "__CODE__": code}
    html = read("app/app.html")
    for key in ("__CSS__", "__FONT__", "__CODE__", "__DATA__"):  # data last, so nothing in it is ever treated as a slot
        html = html.replace(key, parts[key])
    return html


def demo():
    files = [{"name": f"pipeline-{d}.csv", "date": d, "text": (DEMO / f"pipeline-{d}.csv").read_bytes().decode()} for d in DATES]
    markets = {}
    events, labels, _ = read_history(DEMO / "stage-history.csv.gz", DEMO_STAGES, markets=markets)
    day = date.fromisoformat(DATES[1])
    return files, {**forecasts(events, labels, markets, day), "open": open_deals(events, labels, markets, day, DEMO_STAGES)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", help="Use the simulated business")
    parser.add_argument("--previous", type=Path, help="The earlier CRM export")
    parser.add_argument("--current", type=Path, help="The later CRM export")
    parser.add_argument("--dates", nargs=2, type=date.fromisoformat, metavar=("EARLIER", "LATER"), help="When each export was taken, as YYYY-MM-DD")
    parser.add_argument("--history", type=Path, help="One row per stage or amount change, for the forecast. Include a market column to forecast by market")
    parser.add_argument("--stages", help="Open stages in order, for the history. Join names with + to merge them")
    parser.add_argument("--won", default="Closed Won")
    parser.add_argument("--lost", default="Closed Lost")
    parser.add_argument("--date-order", choices=("dmy", "mdy"), help="For the history file, if its dates look like 03/04/2026")
    parser.add_argument("--decimal", choices=("dot", "comma"), help="For the history file, if every amount looks like 50.000")
    parser.add_argument("--keep", nargs="+", default=[], metavar="HEADING",
                        help="Export columns to keep even though the app does not read them. Others are blanked in the saved page")
    parser.add_argument("--columns", nargs="+", default=[], metavar="FIELD=NAME", help="For the history file, for example market=\"Sales Region\"")
    parser.add_argument("--output", type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        if a.demo:
            files, forecast = demo()
        else:
            if not (a.previous and a.current and a.dates):
                raise InputError("Give --previous, --current and --dates, or use --demo")
            if a.dates[0] >= a.dates[1]:
                raise InputError("The first date must be earlier than the second")
            files, blanked = [], []
            for p, d in zip((a.previous, a.current), a.dates):
                text, unused = without_unused(text_of(p), a.keep)
                files.append({"name": p.name, "date": d.isoformat(), "text": text})
                blanked += [h for h in unused if h not in blanked]
            forecast = None
            if a.history:
                columns = dict(c.split("=", 1) for c in a.columns if "=" in c)
                if len(columns) != len(a.columns) or set(columns) - set(NAMES) - set(OPTIONAL):
                    raise InputError("--columns takes " + ", ".join(f"{k}=NAME" for k in (*NAMES, *OPTIONAL)))
                if not a.stages:
                    raise InputError("List your open stages in order with --stages")
                markets = {}
                events, labels, notes = read_history(a.history, a.stages, a.won, a.lost, a.date_order, columns, markets,
                                                     a.decimal, a.dates[1])
                forecast = {**forecasts(events, labels, markets, a.dates[1]), "currency": notes["currency"],
                            "open": open_deals(events, labels, markets, a.dates[1], a.stages, a.won, a.lost),
                            "read": {k: v for k, v in notes.items() if k not in ("rows", "currency") and v}}
        html = page(files, forecast, a.demo)
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(html, encoding="utf-8", newline="\n")
    except (OSError, ValueError, csv.Error) as e:
        parser.error(str(e))
    print("Saved", a.output)
    if not a.demo and blanked:
        print("Left out of the page, because the app does not read them:", ", ".join(blanked) + ". Add --keep to include any")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
