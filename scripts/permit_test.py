"""Test the forecasting methods on San Francisco building permits around the March 2020 shutdown.

  python scripts/permit_test.py --permits i98e-djp9.csv --period practice
  python scripts/permit_test.py --permits i98e-djp9.csv --period steady shutdown --output results/permits/weekly.csv
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

REVIEW = ("additions alterations or repairs", "new construction", "new construction wood frame", "demolitions",
          "grade or quarry or fill or excavate")
COUNTER = ("otc alterations permit", "sign - erect", "wall or painted sign")
GROUPS = {"review": REVIEW, "counter": COUNTER}
ENDED = ("cancelled", "withdrawn", "disapproved", "denied", "revoked", "expired", "suspend", "incomplete")
METHODS = ("original", "results", "refreshed", "chain", "chain_recent", "pace", "flow")
CAP = 1_000_000     # one tower should not decide the score
OPEN_WEEKS = 52     # permits filed longer ago than this leave the pipeline
HORIZON_DAYS, DONE, RECENT = 60, 8, 26
# first Friday of history, first monitored, first scored, last scored, and the last day the code may see
PERIODS = {
    "practice": ("2017-01-06", "2018-01-05", "2018-01-05", "2018-10-26", "2018-12-31"),
    "steady": ("2017-01-06", "2019-01-04", "2019-01-04", "2019-12-27", "2020-02-29"),
    "shutdown": ("2018-01-05", "2020-01-03", "2020-03-20", "2020-12-25", "2021-03-31"),
}


def load(path, until):
    """One row per permit, with everything after `until` hidden."""
    import pandas as pd
    p = pd.read_csv(path, dtype=str).drop_duplicates("permit_number")
    for c in ("filed_date", "approved_date", "issued_date", "status_date"):
        p[c] = pd.to_datetime(p[c], format="ISO8601")
    end = pd.Timestamp(until) + pd.Timedelta(days=1)
    p = p[p.filed_date < end].reset_index(drop=True)
    ended = p.status_date.where(p.status.isin(ENDED) & p.issued_date.isna())
    seen = lambda s: s.where(s < end)
    return pd.DataFrame({"kind": p.permit_type_definition, "filed": p.filed_date, "approved": seen(p.approved_date),
                         "issued": seen(p.issued_date), "ended": seen(ended),
                         "value": pd.to_numeric(p.estimated_cost).clip(upper=CAP).fillna(0.0)})


def weekly_flows(permits, first, last, by="value"):
    """Counts, values and moves by stage and weeks in stage, in the flow model's layout.

    Stage 0 is filed, stage 1 is approved but not issued. Issued counts as won. A permit that is withdrawn,
    cancelled or more than a year old counts as lost.
    """
    import pandas as pd
    from revenue_engine.flow_forecast import AGES, LOST, STAGES, WON
    fridays = pd.date_range(first, last, freq="7D")
    closes = fridays + pd.Timedelta(days=1)  # everything up to the end of Friday is known
    filed, approved, issued, ended = (permits[c].to_numpy() for c in ("filed", "approved", "issued", "ended"))
    worth = permits.value.to_numpy() if by == "value" else np.ones(len(permits))
    week = np.timedelta64(7, "D")

    def state(close):
        close = close.to_datetime64()
        live = (filed < close) & (close - filed <= OPEN_WEEKS * week) & ~(issued < close) & ~(ended < close)
        stage = (approved < close).astype(int)
        since = np.where(stage == 1, np.maximum(approved, filed), filed)
        age = np.clip((close - since) // week, 0, AGES - 1).astype(int)
        return live, stage, age

    n = len(fridays)
    opened, value, paid = (np.zeros((n, STAGES, AGES)) for _ in range(3))
    flows, actual, won = np.zeros((n, STAGES, AGES, STAGES + 2)), np.zeros(n), np.zeros(n)
    now = state(closes[0])
    for t, close in enumerate(closes):
        live, stage, age = now
        pays = live & (issued < (close + pd.Timedelta(days=HORIZON_DAYS)).to_datetime64())
        np.add.at(opened[t], (stage[live], age[live]), 1)
        np.add.at(value[t], (stage[live], age[live]), worth[live])
        np.add.at(paid[t], (stage[pays], age[pays]), 1)
        actual[t] = worth[pays].sum()
        if t + 1 < n:
            now = state(closes[t + 1])
            wins = live & (issued < closes[t + 1].to_datetime64())
            to = np.where(wins, WON, np.where(now[0], now[1], LOST))
            np.add.at(flows[t], (stage[live], age[live], to[live]), 1)
            won[t + 1] = worth[wins].sum()
    return dict(fridays=fridays, open=opened, value=value, flows=flows, paid=paid, actual=actual, won=won)


def forecasts(f, first):
    """The seven contest methods with their published settings. Nothing after each Friday is used."""
    from revenue_engine.flow_forecast import FORWARD, expected_moves, flow_model, weekly_table, win_chance
    opened, value, flows, paid, actual = (f[k] for k in ("open", "value", "flows", "paid", "actual"))
    weeks = range(first, len(opened))
    training = slice(0, first - DONE)  # Fridays whose 60 days had passed when monitoring began
    count, wins, staged = opened.sum(2), paid.sum(2), value.sum(2)
    rates = wins[training].sum(0) / np.maximum(count[training].sum(0), 1)
    base = staged @ rates
    history = weekly_table(flows[:first - 1].sum(0))
    moves = (flows * FORWARD[None, :, None, :]).sum((1, 2, 3))
    normal = np.array([expected_moves(history, o)[0] for o in opened])
    recent = lambda t, x: x[max(first - 1, t - 8):t].sum()

    def refreshed(t):
        w = slice(max(0, t - DONE - RECENT), t - DONE)
        return staged[t] @ ((wins[w].sum(0) + 10 * rates) / (count[w].sum(0) + 10))

    out = {
        "original": [base[t] for t in weeks],
        "results": [base[t] * actual[t - DONE - 8:t - DONE].sum() / base[t - DONE - 8:t - DONE].sum() for t in weeks],
        "refreshed": [refreshed(t) for t in weeks],
        "chain": [(value[t] * win_chance(history)).sum() for t in weeks],
        "chain_recent": [(value[t] * win_chance(weekly_table(flows[t - RECENT:t].sum(0)))).sum() for t in weeks],
        "pace": [base[t] * recent(t, moves) / recent(t, normal) for t in weeks],
        # The log holds one cost per permit, so the closing-price correction has nothing to see and stays at one.
        "flow": [r["forecast"] for r in flow_model(opened, value, flows, f["won"], f["won"], first)],
    }
    return {m: np.array(v, float) for m, v in out.items()}


def progress(f, first):
    """Forward moves seen each Friday, with their expected number and variance from history."""
    from revenue_engine.flow_forecast import FORWARD, weekly_table
    opened, flows = f["open"][:-1], f["flows"][:-1]
    chance = (weekly_table(f["flows"][:first - 1].sum(0)) * FORWARD[:, None, :]).sum(-1)
    return ((flows * FORWARD[None, :, None, :]).sum((1, 2, 3)), (opened * chance).sum((1, 2)),
            (opened * chance * (1 - chance)).sum((1, 2)))


def run(path, period):
    """Weekly rows for both groups, scored by value and by number of permits."""
    import pandas as pd
    start, monitor, score, last, until = PERIODS[period]
    permits, rows = load(path, until), []
    for group, kinds in GROUPS.items():
        for by in ("value", "permits"):
            f = weekly_flows(permits[permits.kind.isin(kinds)], start, last, by)
            first = f["fridays"].get_loc(pd.Timestamp(monitor))
            made, (moved, expected, variance) = forecasts(f, first), progress(f, first)
            for t, day in enumerate(f["fridays"][1:], 1):
                scored = day >= pd.Timestamp(score)
                rows.append(dict(period=period, group=group, by=by, friday=day.date().isoformat(),
                                 phase="history" if t < first else "scored" if scored else "watch",
                                 moved=int(moved[t - 1]), expected=round(float(expected[t - 1]), 4),
                                 variance=round(float(variance[t - 1]), 4), actual=round(f["actual"][t]) if scored else "",
                                 **{m: round(float(made[m][t - first]), 1) if scored else "" for m in METHODS}))
    return rows


def warning(rows):
    """The published caution rule, with weekly noise measured on history as in the loan test."""
    from revenue_engine.early_warning import CLOSE_AT, OPEN_AT, WINDOW, caution, openings, recent_score, shortfall
    z = {phase: [shortfall(float(r["moved"]), float(r["expected"]), float(r["variance"])) for r in rows
                 if (r["phase"] == "history") == (phase == "history")] for phase in ("history", "live")}
    spread = max(1.0, float(np.std(z["history"], ddof=1)))
    days = [r["friday"] for r in rows if r["phase"] != "history"]
    state = caution(recent_score([v / spread for v in z["live"]], WINDOW), OPEN_AT, CLOSE_AT)
    return {"noise_multiplier": round(spread, 3), "opened": [days[i] for i in openings(state)], "weeks_open": sum(state)}


def evaluate(rows, block=9, draws=5000):
    """Error, bias, and the flow model's change in error against each rival with a 9-week block interval."""
    out = {}
    for key in dict.fromkeys((r["period"], r["group"], r["by"]) for r in rows):
        every = [r for r in rows if (r["period"], r["group"], r["by"]) == key]
        mine = [r for r in every if r["phase"] == "scored"]
        actual = np.array([float(r["actual"]) for r in mine])
        gap = np.array([[float(r[m]) for m in METHODS] for r in mine]) - actual[:, None]
        error, n = np.abs(gap), len(mine)
        starts = np.random.default_rng(2026).integers(0, n - block + 1, (draws, -(-n // block)))
        picks = (starts[:, :, None] + np.arange(block)).reshape(draws, -1)[:, :n]
        total, flow, against = error[picks].sum(1), METHODS.index("flow"), {}
        for j, m in enumerate(METHODS[:-1]):
            change = np.sort(total[:, flow] / total[:, j] - 1)
            against[m] = [round(float(v), 4) for v in (error[:, flow].sum() / error[:, j].sum() - 1,
                                                       change[int(.025 * draws) - 1], change[int(.975 * draws) - 1])]
        speed = lambda part: round(sum(float(r["moved"]) for r in part) / sum(float(r["expected"]) for r in part), 4)
        out["/".join(key)] = {
            "weeks": n, "average_actual": round(float(actual.mean())),
            "speed": {"first_8_weeks": speed(mine[1:9]), "whole_window": speed(mine)},  # 1 is the usual pace
            "error": dict(zip(METHODS, (error.sum(0) / actual.sum()).round(4).tolist())),
            "bias": dict(zip(METHODS, (gap.sum(0) / actual.sum()).round(4).tolist())),
            "flow_against": against, "warning": warning(every)}
    return out


def judge(result):
    """The published pass marks. Only full-review permits count."""
    shut, steady = ([result[f"{p}/review/{by}"] for by in ("value", "permits")] for p in ("shutdown", "steady"))
    beats = [r["flow_against"]["original"][0] <= -0.2 and r["flow_against"]["original"][2] < 0 for r in shut]
    opened = shut[1]["warning"]["opened"]
    return {
        "a_slowdown_happened": shut[1]["speed"]["first_8_weeks"] <= 0.8,
        "shutdown_against_original": {2: "supports", 1: "mixed", 0: "does not support"}[sum(beats)],
        "shutdown_ahead_of": {m: all(r["flow_against"][m][0] < 0 for r in shut) for m in ("chain_recent", "refreshed")},
        "steady_against_original": all(r["flow_against"]["original"][0] <= 0.1 for r in steady),
        "caution_within_8_weeks": any("2020-03-20" <= d <= "2020-05-15" for d in opened),
        "at_most_one_caution_in_2019": len(steady[1]["warning"]["opened"]) <= 1}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--permits", type=Path, help="The CSV from data.sf.gov")
    source.add_argument("--weekly", type=Path, help="A weekly file this script wrote earlier")
    parser.add_argument("--period", choices=PERIODS, nargs="+", default=["practice"])
    parser.add_argument("--output", type=Path)
    a = parser.parse_args(argv)
    if a.permits:
        rows = [r for p in a.period for r in run(a.permits, p)]
        if a.output:
            a.output.parent.mkdir(parents=True, exist_ok=True)
            with a.output.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
    else:
        with a.weekly.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f, strict=True))
    result = evaluate(rows)
    if {"steady", "shutdown"} <= {r["period"] for r in rows}:
        result["verdict"] = judge(result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
