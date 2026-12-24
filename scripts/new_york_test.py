"""A second real shutdown: New York building applications, March to June 2020.

The plan is in docs/new-york-protocol.md. Print the download link, then check the code on 2017 and 2018 only:

  python scripts/new_york_test.py link
  python scripts/new_york_test.py practice --jobs new-york.csv
"""
import argparse
import csv
import json
from pathlib import Path
import sys
from urllib.parse import quote

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import permit_test as permits  # noqa: E402

COLUMNS = ("job__", "job_type", "job_status", "professional_cert", "pre__filing_date", "paid", "assigned", "approved", "fully_permitted",
           "withdrawal_flag", "special_action_status", "special_action_date", "latest_action_date", "initial_cost")
YEARS = range(2015, 2021)
CAP, OPEN_WEEKS = 1_000_000, 104  # one tower should not decide the score; older applications leave the pipeline
# first Friday of history, first monitored, first scored, last scored, and the last day the code may see
PERIODS = {
    "practice": ("2017-01-06", "2018-01-05", "2018-01-05", "2018-10-26", "2018-12-31"),
    "steady": ("2017-01-06", "2019-01-04", "2019-01-04", "2019-12-27", "2020-02-29"),
    "shutdown": ("2018-01-05", "2020-01-03", "2020-03-27", "2020-12-25", "2021-03-31"),
}
CLOSED, REOPENED, CAUTION_BY = "2020-03-27", "2020-06-08", "2020-05-22"
CLEARLY_OFF = 0.10  # the correction for past forecasts that leaned one way, as in docs/robustness-protocol.md
FIELDS = ("period", "by", "friday", "phase", "moved", "expected", "variance", "caution", "actual", "original", "flow", "levelled",
          "right_date", "low", "high")


def link():
    """Only the columns the test needs, so no names or addresses are downloaded."""
    years = " or ".join(f"pre__filing_date like '%/{y}'" for y in YEARS)
    ask = {"$select": ",".join(COLUMNS), "$where": f"doc__='01' and ({years})", "$order": "job__", "$limit": "2000000"}
    return "https://data.cityofnewyork.us/resource/ic3t-wcy2.csv?" + "&".join(f"{k}={quote(v, safe=',')}" for k, v in ask.items())


def load(path, until):
    """One row per full-review application, with everything after `until` hidden."""
    import pandas as pd
    j = pd.read_csv(path, dtype=str)
    missing = set(COLUMNS) - set(j.columns)
    if missing:
        raise ValueError(f"The file has no column called {', '.join(sorted(missing))}. Download it from the link this script prints")
    latest = pd.to_datetime(j.latest_action_date, format="%m/%d/%Y", errors="coerce")
    j = j.loc[latest.sort_values(kind="stable", na_position="first").index].drop_duplicates("job__", keep="last").sort_index()
    j = j[~j.job_type.isin(("SC", "SI"))]  # land subdivisions never get a building permit
    j = j[j.professional_cert.fillna("").str.strip().str.upper() != "Y"]  # self-certified plans skip the examiner
    day = {c: pd.to_datetime(j[c], format="%m/%d/%Y", errors="coerce") for c in
           ("pre__filing_date", "assigned", "approved", "fully_permitted", "special_action_date")}
    end = pd.Timestamp(until) + pd.Timedelta(days=1)
    # W is withdrawn. C is set 60 days after filing on applications that went no further.
    withdrawn = j.special_action_status.fillna("").str.strip().str.upper().isin(("W", "C")) & day["fully_permitted"].isna()
    seen = lambda s: s.where(s < end)
    cost = pd.to_numeric(j.initial_cost.str.replace(r"[$,\s]", "", regex=True), errors="coerce")
    out = pd.DataFrame({"filed": day["pre__filing_date"], "assigned": seen(day["assigned"]), "approved": seen(day["approved"]),
                        "issued": seen(day["fully_permitted"]), "ended": seen(day["special_action_date"].where(withdrawn)),
                        "value": cost.clip(0, CAP).fillna(0.0)})
    return out[out.filed < end].reset_index(drop=True)


def weekly_flows(jobs, first, last, by="value"):
    """Counts, values and moves in the flow model's layout. Stages: filed, with an examiner, approved. Permitted is a win."""
    import pandas as pd
    from revenue_engine.flow_forecast import AGES, LOST, STAGES, WON
    fridays = pd.date_range(first, last, freq="7D")
    closes = [(d + pd.Timedelta(days=1)).to_datetime64() for d in fridays]  # everything up to the end of Friday is known
    filed, assigned, approved, issued, ended = (jobs[c].to_numpy() for c in ("filed", "assigned", "approved", "issued", "ended"))
    worth, week = jobs.value.to_numpy() if by == "value" else np.ones(len(jobs)), np.timedelta64(7, "D")

    def state(close):
        live = (filed < close) & (close - filed <= OPEN_WEEKS * week) & ~(issued < close) & ~(ended < close)
        stage = np.where(approved < close, 2, np.where(assigned < close, 1, 0))
        since = np.where(stage == 2, np.fmax(approved, filed), np.where(stage == 1, np.fmax(assigned, filed), filed))
        return live, stage, np.clip((close - since) // week, 0, AGES - 1).astype(int)

    n = len(fridays)
    opened, value, paid = (np.zeros((n, STAGES, AGES)) for _ in range(3))
    flows, actual, won = np.zeros((n, STAGES, AGES, STAGES + 2)), np.zeros(n), np.zeros(n)
    now = state(closes[0])
    for t, close in enumerate(closes):
        live, stage, age = now
        pays = live & (issued < close + np.timedelta64(60, "D"))
        for table, mask, weight in ((opened, live, 1), (value, live, worth[live]), (paid, pays, 1)):
            np.add.at(table[t], (stage[mask], age[mask]), weight)
        actual[t] = worth[pays].sum()
        if t + 1 < n:
            now = state(closes[t + 1])
            wins = live & (issued < closes[t + 1])
            to = np.where(wins, WON, np.where(now[0], now[1], LOST))
            np.add.at(flows[t], (stage[live], age[live], to[live]), 1)
            won[t + 1] = worth[wins].sum()
    return dict(fridays=fridays, open=opened, value=value, flows=flows, paid=paid, actual=actual, won=won)


def run(jobs_file, period, miss=None):
    """Weekly rows by value and by number. `miss` holds the usual miss measured in 2019, needed for the ranges."""
    import pandas as pd
    from revenue_engine.early_warning import CLOSE_AT, OPEN_AT, WINDOW, caution, recent_score, shortfall
    from revenue_engine.flow_forecast import LOST, weekly_table, win_chance
    from revenue_engine.recovery import scenario_range, scenarios, speed_now, win_chance_along
    start, monitor, score, last, until = PERIODS[period]
    jobs, rows = load(jobs_file, until), []
    for by in ("value", "number"):
        f = weekly_flows(jobs, start, last, by)
        first = f["fridays"].get_loc(pd.Timestamp(monitor))
        made, (moved, expected, variance) = permits.forecasts(f, first), permits.progress(f, first)
        table = weekly_table(f["flows"][:first - 1].sum(0))
        lost = f["flows"][..., LOST].sum((1, 2)), (f["open"] * table[..., LOST]).sum((1, 2))
        z = [shortfall(*r) for r in zip(moved, expected, variance)]
        spread = max(1.0, float(np.std(z[:first - 1], ddof=1)))
        state = caution(recent_score([v / spread for v in z[first - 1:]], WINDOW), OPEN_AT, CLOSE_AT)
        done = slice(0, first - 8)
        level = f["actual"][done].sum() / (f["value"][done] * win_chance(table)).sum()
        level = level if abs(level - 1) >= CLEARLY_OFF else 1.0
        for t, friday in enumerate(f["fridays"][1:], 1):
            live, scored = t >= first, friday >= pd.Timestamp(score)
            row = dict.fromkeys(FIELDS, "")
            row.update(period=period, by=by, friday=friday.date().isoformat(), phase="history" if not live else "scored" if scored else "watch",
                       moved=int(moved[t - 1]), expected=round(float(expected[t - 1]), 4), variance=round(float(variance[t - 1]), 4),
                       caution=int(state[t - first]) if live else "")
            if scored:
                flow = float(made["flow"][t - first])
                row.update(actual=round(f["actual"][t]), original=round(float(made["original"][t - first]), 1), flow=round(flow, 1),
                           levelled=round(flow * level, 1))
                if period == "shutdown" and miss and state[t - first]:
                    speeds = speed_now(moved[:t], expected[:t]), speed_now(lost[0][:t], lost[1][:t])
                    low, high = scenario_range(scenarios(table, f["value"][t], *speeds), miss[by])
                    closed = max(0, int(np.ceil((pd.Timestamp(REOPENED) - friday).days / 7)))
                    path = [speeds if w < closed else (1.0, 1.0) for w in range(9)]
                    row.update(low=round(low, 1), high=round(high, 1),
                               right_date=round(float((f["value"][t] * win_chance_along(table, path)).sum()), 1))
            rows.append(row)
    return rows


def error(rows, name):
    return sum(abs(float(r[name]) - float(r["actual"])) for r in rows) / sum(float(r["actual"]) for r in rows)


def evaluate(rows):
    """Every figure the plan asks for, and the pass marks when both test periods are present."""
    from revenue_engine.early_warning import openings
    out, pick = {}, lambda p, by, phase=None: [r for r in rows if (r["period"], r["by"]) == (p, by) and (not phase or r["phase"] == phase)]
    for period, by in dict.fromkeys((r["period"], r["by"]) for r in rows):
        scored, live = pick(period, by, "scored"), [r for r in pick(period, by) if r["phase"] != "history"]
        out[f"{period}/{by}"] = {
            "weeks": len(scored), "error": {m: round(error(scored, m), 4) for m in ("original", "flow", "levelled")},
            "bias": {m: round(sum(float(r[m]) for r in scored) / sum(float(r["actual"]) for r in scored) - 1, 4) for m in ("original", "flow", "levelled")},
            "caution_opened": [live[i]["friday"] for i in openings([str(r["caution"]) == "1" for r in live])]}
    if not {"steady", "shutdown"} <= {r["period"] for r in rows}:
        return out
    speed = lambda part: sum(float(r["moved"]) for r in part) / sum(float(r["expected"]) for r in part)
    first8 = pick("shutdown", "number", "scored")[1:9]
    inside, dated = {}, {}
    for by in ("value", "number"):
        ranged = [r for r in pick("shutdown", by, "scored") if r["low"] != ""]
        closed = [r for r in ranged if r["friday"] < REOPENED]
        inside[by] = round(sum(float(r["low"]) <= float(r["actual"]) <= float(r["high"]) for r in ranged) / len(ranged), 4) if ranged else None
        dated[by] = round(error(closed, "right_date") / error(closed, "flow") - 1, 4) if closed else None
    opened = out["shutdown/number"]["caution_opened"]
    out["verdict"] = {
        "speed_in_the_first_8_weeks": round(speed(first8), 4), "a_slowdown_happened": speed(first8) <= 0.8,
        "caution_in_time": any(CLOSED <= d <= CAUTION_BY for d in opened),
        "at_most_one_caution_in_2019": len(out["steady/number"]["caution_opened"]) <= 1,
        "share_inside_range": inside, "range_holds": all(v is not None and v >= 0.8 for v in inside.values()),
        "right_date_against_flow": dated, "right_date_helps": all(v is not None and v <= -0.2 for v in dated.values())}
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("link", "practice", "test", "evaluate"))
    parser.add_argument("--jobs", type=Path, help="The CSV from the link")
    parser.add_argument("--weekly", type=Path, help="Weekly file to write, or to read with evaluate")
    a = parser.parse_args(argv)
    if a.command == "link":
        print(link())
        return
    if a.command == "evaluate":
        with a.weekly.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f, strict=True))
    else:
        if not a.jobs:
            parser.error(f"{a.command} needs --jobs")
        if a.command == "practice":
            rows = run(a.jobs, "practice")
        else:
            from revenue_engine.recovery import usual_miss
            rows = run(a.jobs, "steady")
            scored = lambda by: [r for r in rows if r["by"] == by and r["phase"] == "scored"]
            rows += run(a.jobs, "shutdown", {by: usual_miss(*([float(r[k]) for r in scored(by)] for k in ("flow", "actual"))) for by in ("value", "number")})
        if a.weekly:
            a.weekly.parent.mkdir(parents=True, exist_ok=True)
            with a.weekly.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, FIELDS, lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
    print(json.dumps(evaluate(rows), indent=2))


if __name__ == "__main__":
    main()
