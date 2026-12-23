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
import json
from pathlib import Path

from .outlook import DEMO_STAGES, NAMES, OPTIONAL, InputError, outlook, read_history

WEB = Path(__file__).with_name("web")
DEMO = WEB / "demo"
DATES = ("2026-12-11", "2026-12-18")
ENOUGH = 10  # deals expected to move each week. Below this only a severe slowdown would show: docs/detection-limits.md


def forecasts(events, labels, markets, as_of):
    """The same outlook for the whole business and for each market. A small market gets a reason, not a number."""
    def one(rows):
        try:
            data = outlook(rows, labels, as_of)
        except InputError as e:
            return {"withheld": "history", "reason": str(e)}
        if data["sensitivity"]["expected_moves_per_week"] < ENOUGH:
            return {"withheld": "small", "moves": data["sensitivity"]["expected_moves_per_week"], "needed": ENOUGH,
                    **{k: data[k] for k in ("as_of", "open_deals", "open_value")}}
        return data
    groups = {}
    for e in events:
        if e[0] in markets:
            groups.setdefault(markets[e[0]], []).append(e)
    return {"all": one(events), "markets": {m: one(rows) for m, rows in sorted(groups.items())}, "stages": labels}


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
    return files, forecasts(events, labels, markets, date.fromisoformat(DATES[1]))


def text_of(path):
    raw = Path(path).read_bytes()
    if raw[:2] == b"PK":
        raise InputError(f"{path} is an Excel workbook. Save it as CSV first")
    for encoding in ("utf-16" if raw[:2] == b"\xff\xfe" else "utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise InputError(f"Cannot read {path}")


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
            files = [{"name": p.name, "date": d.isoformat(), "text": text_of(p)} for p, d in zip((a.previous, a.current), a.dates)]
            forecast = None
            if a.history:
                columns = dict(c.split("=", 1) for c in a.columns if "=" in c)
                if len(columns) != len(a.columns) or set(columns) - set(NAMES) - set(OPTIONAL):
                    raise InputError("--columns takes " + ", ".join(f"{k}=NAME" for k in (*NAMES, *OPTIONAL)))
                if not a.stages:
                    raise InputError("List your open stages in order with --stages")
                markets = {}
                events, labels, notes = read_history(a.history, a.stages, a.won, a.lost, a.date_order, columns, markets)
                forecast = {**forecasts(events, labels, markets, a.dates[1]), "currency": notes["currency"]}
        html = page(files, forecast, a.demo)
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(html, encoding="utf-8", newline="\n")
    except (OSError, ValueError, csv.Error) as e:
        parser.error(str(e))
    print("Saved", a.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
