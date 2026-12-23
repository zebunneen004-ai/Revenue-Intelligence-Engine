"""Compare pace adjustment with established forecasting methods on the same simulated businesses."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from early_warning_study import ARMS, DISCOUNT, SEASON, SHOCKS, FRIDAYS, change_week  # noqa: E402

FIRST_MONITORED = 114  # 8 August 2025, counting Fridays from 2 June 2023
WEEKS = 174


def count_flows(raw, horizon=60):
    """Weekly counts and values by stage and weeks in stage, with each deal's next move."""
    import pandas as pd
    from revenue_engine.flow_forecast import AGES, STAGES
    from revenue_engine.snapshots import STAGE_ORDER

    start = np.datetime64("2023-06-02")
    day = lambda s: ((pd.to_datetime(s).to_numpy("datetime64[D]") - start) / np.timedelta64(1, "D"))
    opps = raw["opportunities"].reset_index(drop=True)
    index = pd.Series(opps.index, index=opps.opportunity_id)
    h = raw["stage_history"].sort_values(["opportunity_id", "entered_at", "event_index"])
    who = index.loc[h.opportunity_id].to_numpy()
    state = h.stage.map({**STAGE_ORDER, "Closed Won": STAGES, "Closed Lost": STAGES + 1}).to_numpy()
    when = day(h.entered_at)
    keep = np.r_[True, (who[1:] != who[:-1]) | (state[1:] != state[:-1])]  # a repeated stage is one stay
    who, state, when = who[keep], state[keep], when[keep]
    last = np.r_[who[1:] != who[:-1], True]
    first_week = np.maximum(np.ceil(when / 7), 0).astype(int)
    next_week = np.where(last, WEEKS, np.r_[np.maximum(np.ceil(when[1:] / 7), 0), WEEKS]).astype(int)
    next_week = np.minimum(next_week, WEEKS)
    count = np.maximum(next_week - first_week, 0)
    row = np.repeat(np.arange(len(who)), count)
    week = np.repeat(first_week, count) + np.arange(len(row)) - np.repeat(np.cumsum(count) - count, count)
    s, deal = state[row], who[row]
    age = np.minimum(((week * 7 - when[row]) // 7).astype(int), AGES - 1)
    follows = np.r_[(deal[1:] == deal[:-1]) & (week[1:] == week[:-1] + 1), False]
    nxt = np.where(follows, np.r_[s[1:], 0], -1)

    a = raw["amount_history"].sort_values(["effective_at"], kind="stable")
    left = pd.DataFrame({"deal": deal, "at": (start + (week * 7).astype("timedelta64[D]")).astype("datetime64[ns]")})
    left["row"] = np.arange(len(left))
    right = pd.DataFrame({"deal": index.loc[a.opportunity_id].to_numpy(),
                          "at": pd.to_datetime(a.effective_at).to_numpy("datetime64[ns]"), "amount": a.amount.to_numpy()})
    amount = pd.merge_asof(left.sort_values("at"), right, on="at", by="deal").sort_values("row").amount.to_numpy()
    final = right.groupby("deal").amount.last().reindex(range(len(opps))).to_numpy()
    closed = day(opps.closed_at)
    won = opps.final_status.eq("Closed Won").to_numpy()
    is_open = s < STAGES
    pays = is_open & won[deal] & (closed[deal] <= week * 7 + horizon)

    def tally(mask, value=None, extra=()):
        shape = (WEEKS, STAGES, AGES, *(n for _, n in extra))
        keys = np.ravel_multi_index((week[mask], s[mask], age[mask], *(k[mask] for k, _ in extra)), shape)
        weights = None if value is None else value[mask]
        return np.bincount(keys, weights, int(np.prod(shape))).reshape(shape)

    moved = is_open & (nxt >= 0)
    wins = moved & (nxt == STAGES)
    by_week = lambda mask, value: np.bincount(week[mask] + 1, value[mask], WEEKS + 1)[:WEEKS]
    return dict(open=tally(is_open), value=tally(is_open, amount), flows=tally(moved, extra=((nxt, STAGES + 2),)),
                paid=tally(pays), actual=np.bincount(week[pays], final[deal][pays], WEEKS),
                won_before=by_week(wins, amount), won_final=by_week(wins, final[deal]))


def simulate(job):
    """All flows for one business and one simulated history. Stable histories also give the discount arm."""
    import pandas as pd
    import yaml
    from revenue_engine.simulate import clean_for_model, generate
    seed, arm = job
    change = FRIDAYS[change_week(seed)]
    shock = SHOCKS.get(arm.removeprefix("seasonal_"))
    cfg = yaml.safe_load(Path("config/scale20k.yaml").read_text(encoding="utf-8"))
    cfg["seed"] = seed
    sim = cfg["simulation"]
    sim.update(n_opportunities=2000, regime_shift_date=change.isoformat(), regime_shift_enabled=bool(shock))
    if shock:
        sim.update(regime_post_conversion_multiplier=shock[0], regime_post_cycle_multiplier=shock[1])
    if arm.startswith("seasonal"):
        sim["seasonality"] = SEASON
    raw = clean_for_model(generate(cfg))
    out = {arm: count_flows(raw)}
    if arm == "stable":
        o = raw["opportunities"]
        won = o.loc[(o.final_status == "Closed Won") & (o.closed_at >= pd.Timestamp(change))]
        last = raw["amount_history"].sort_values(["opportunity_id", "effective_at"]).groupby("opportunity_id").amount.last()
        cut = pd.DataFrame({"opportunity_id": won.opportunity_id, "effective_at": won.closed_at,
                            "amount": (won.opportunity_id.map(last) * DISCOUNT).round(2), "reason": "discount"})
        raw["amount_history"] = pd.concat([raw["amount_history"], cut], ignore_index=True)
        out["discount"] = count_flows(raw)
    return seed, out


METHODS = ("original", "results", "refreshed", "chain", "chain_recent", "pace", "flow")
FIELDS = ("seed", "arm", "friday", "actual", *METHODS)
RECENT = 26


def quarter_weeks():
    import pandas as pd
    fridays = pd.date_range("2023-06-02", periods=WEEKS, freq="7D")
    return np.minimum(((fridays - (fridays - pd.offsets.QuarterEnd(1))).days // 7).to_numpy(), 12)


def forecasts(f):
    """Every method, using only what was known on each Friday."""
    from revenue_engine.flow_forecast import CALENDAR_PRIOR, FORWARD, expected_moves, flow_model, weekly_table, win_chance
    opened, value, flows, paid, actual = (f[k].astype(float) for k in ("open", "value", "flows", "paid", "actual"))
    first, weeks = FIRST_MONITORED, range(FIRST_MONITORED, WEEKS)
    training = slice(0, 57)  # the forecast's original training year
    rates = paid[training].sum((0, 2)) / opened[training].sum((0, 2))
    staged = value.sum(2)
    base = staged @ rates
    done = 8  # results from t - 9 and earlier have had their 60 days

    def refreshed(t):
        w = slice(t - done - RECENT, t - done)
        return staged[t] @ ((paid[w].sum((0, 2)) + 10 * rates) / (opened[w].sum((0, 2)) + 10))

    history = weekly_table(flows[:first - 1].sum(0))
    quarter = quarter_weeks()
    moves = (flows * FORWARD[None, :, None, :]).sum((1, 2, 3))
    normal = np.array([expected_moves(history, opened[t])[0] for t in range(WEEKS)])
    label = quarter[np.minimum(np.arange(WEEKS) + 1, WEEKS - 1)]
    for q in np.unique(label):
        used = np.flatnonzero(label[:first - 1] == q)
        normal[label == q] *= (moves[used].sum() + CALENDAR_PRIOR) / (normal[used].sum() + CALENDAR_PRIOR)
    recent = lambda t, x: x[max(first - 1, t - 8):t].sum()
    out = {
        "original": base[first:],
        "results": np.array([base[t] * actual[t - done - 8:t - done].sum() / base[t - done - 8:t - done].sum() for t in weeks]),
        "refreshed": np.array([refreshed(t) for t in weeks]),
        "chain": np.array([(value[t] * win_chance(history)).sum() for t in weeks]),
        "chain_recent": np.array([(value[t] * win_chance(weekly_table(flows[t - RECENT:t].sum(0)))).sum() for t in weeks]),
        "pace": np.array([base[t] * recent(t, moves) / recent(t, normal) for t in weeks]),
        "flow": np.array([r["forecast"] for r in flow_model(opened, value, flows, f["won_before"], f["won_final"],
                                                             first, calendar=quarter)]),
    }
    return actual[first:], out


def rows_for(job):
    seed, histories = simulate(job)
    rows = []
    for arm, f in histories.items():
        actual, made = forecasts(f)
        rows += [(seed, arm, FRIDAYS[i].isoformat(), round(actual[i]), *(round(made[m][i]) for m in METHODS))
                 for i in range(len(FRIDAYS))]
    return rows


def generate(output, seeds, workers, seconds=None):
    """Append whole businesses, so an interrupted run can be resumed with the same command."""
    import time
    began = time.time()
    done = set()
    if output.exists():
        with output.open(encoding="utf-8", newline="") as f:
            kept = list(csv.reader(f))
        if tuple(kept[0]) != FIELDS:
            raise ValueError("Unexpected columns")
        done = {int(r[0]) for r in kept[1:]}
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(",".join(FIELDS) + "\n", encoding="utf-8")
    with ProcessPoolExecutor(workers) as pool:
        for seed in seeds:
            if seed in done:
                continue
            if seconds and time.time() - began > seconds:
                return False
            parts = {}
            for block in pool.map(rows_for, [(seed, a) for a in ARMS if a != "discount"]):
                for r in block:
                    parts.setdefault(r[1], []).append(r)
            with output.open("a", encoding="utf-8", newline="") as f:
                csv.writer(f, lineterminator="\n").writerows(r for a in ARMS for r in parts[a])
    return True


def load(path):
    """Error and revenue after the change date, per business, scenario and method."""
    runs = {}
    with Path(path).open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, strict=True):
            runs.setdefault((int(r["seed"]), r["arm"]), []).append([float(r[k]) for k in FIELDS[3:]])
    seeds = sorted({s for s, _ in runs})
    if set(runs) != {(s, a) for s in seeds for a in ARMS} or any(len(v) != 60 for v in runs.values()):
        raise ValueError("Incomplete contest")
    size = (len(seeds), len(ARMS))
    actual, error, bias, inside, width = (np.zeros(s) for s in (size, *[(*size, len(METHODS))] * 4))
    for (seed, arm), values in runs.items():
        i, j, v = seeds.index(seed), ARMS.index(arm), np.array(values)
        gap = v[:, 1:] - v[:, :1]
        after = slice(change_week(seed) + 1, None)
        actual[i, j] = v[after, 0].sum()
        error[i, j], bias[i, j] = np.abs(gap[after]).sum(0), gap[after].sum(0)
        hits = []
        for t in range(change_week(seed) + 1, 60):
            known = np.sort(np.abs(gap[:t - 8]), 0)
            radius = known[-(-(len(known) + 1) * 4 // 5) - 1]
            low = np.maximum(0, v[t, 1:] - radius)
            hits.append((np.where((v[t, 0] >= low) & (v[t, 0] <= v[t, 1:] + radius), 1, 0), v[t, 1:] + radius - low))
        inside[i, j], width[i, j] = np.mean([h[0] for h in hits], 0), np.mean([h[1] for h in hits], 0)
    return actual, error, bias, inside, width


def score(actual, error, pick):
    """Total error as a share of actual revenue, averaged over every scenario except discounting.

    Only the flow model watches closing prices, so discounting would flatter it. It is scored alone.
    """
    fair = [i for i, arm in enumerate(ARMS) if arm != "discount"]
    return (error[pick].sum(0) / actual[pick].sum(0)[:, None])[fair].mean(0)


def evaluate(path):
    actual, error, bias, inside, width = load(path)
    n, m, a = len(actual), METHODS.index, ARMS.index
    rng = np.random.default_rng(2026)
    draws = [rng.integers(0, n, n) for _ in range(5000)]
    everyone = np.arange(n)

    def check(statistic, limit):
        values = np.sort([statistic(d) for d in draws])
        low, high, value = values[124], values[4874], statistic(everyone)
        return {"value": round(float(value), 4), "interval_95": [round(float(low), 4), round(float(high), 4)],
                "passed": bool(value <= limit and (limit > 0 or high < 0))}

    overall = lambda rival: lambda p: (s := score(actual, error, p))[m("flow")] / s[m(rival)] - 1
    within = lambda arm: lambda p: error[p, a(arm), m("flow")].sum() / error[p, a(arm), m("original")].sum() - 1
    checks = {f"flow_against_{rival}": check(overall(rival), 0.0) for rival in ("pace", "refreshed", "chain", "chain_recent", "results")}
    checks["large_slowdown_against_original"] = check(within("large"), -0.2)
    checks["discounting_against_original"] = check(within("discount"), -0.2)
    checks["stable_against_original"] = check(within("stable"), 0.02)
    whole = score(actual, error, everyone)
    table = lambda x: {arm: {k: round(float(x[i, j]), 4) for j, k in enumerate(METHODS)} for i, arm in enumerate(ARMS)}
    return {"businesses": n, "checks": checks, "error_without_discounting": {k: round(float(whole[j]), 4) for j, k in enumerate(METHODS)},
            "error": table(error.sum(0) / actual.sum(0)[:, None]), "bias": table(bias.sum(0) / actual.sum(0)[:, None]),
            "coverage": table(inside.mean(0)), "relative_width": table(width.mean(0) / width.mean(0)[:, :1])}


def main(argv=None):
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--first-seed", type=int, required=True)
    g.add_argument("--runs", type=int, required=True)
    g.add_argument("--workers", type=int, default=2)
    g.add_argument("--seconds", type=int, help="Stop cleanly after about this long. Run again to resume")
    g.add_argument("--output", type=Path, required=True)
    e = sub.add_parser("evaluate")
    e.add_argument("--input", type=Path, required=True)
    e.add_argument("--output", type=Path)
    a = parser.parse_args(argv)
    if a.command == "generate":
        finished = generate(a.output, range(a.first_seed, a.first_seed + a.runs), a.workers, a.seconds)
        print("Complete" if finished else "Stopped early. Run the same command to resume")
        return
    text = json.dumps(evaluate(a.input), indent=2) + "\n"
    print(text)
    if a.output:
        a.output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
