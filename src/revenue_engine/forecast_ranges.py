"""Replay archived 60-day synthetic forecasts using only matured errors."""
import argparse
import csv
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
import io
import json
from pathlib import Path

AUDIT = Path("powerbi/data/WeeklyModelAudit.csv")
FIELDS = ("snapshot_date", "actual_aed", "open_pipeline_aed", "deal_snapshots",
          "wins_within_60d", "forecast_aed", "model_name", "bias_aed", "absolute_error_aed")
BASE = "Historical stage rates"
CORRECTED = "Stage rates + median correction"
MODELS = (BASE, "Simple logistic", "Rich CRM logistic", "Fixed stage weighting",
          "Forecast category", "Raw in-window pipeline")
HORIZON = timedelta(days=60)
MIN_HISTORY = 12
LEVELS = (80, 90)


@dataclass(frozen=True)
class Week:
    day: date
    actual: int
    points: dict[str, int]


def number(value):
    try:
        amount = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Invalid weekly amount") from exc
    if not amount.is_finite() or abs(amount) > 10**13:
        raise ValueError("Non-finite or unsupported audit amount")
    return amount


def cents(amount):
    return int((amount * 100).to_integral_value(rounding=ROUND_HALF_UP))


def read_audit(raw):
    """Validate repeated truths and the redundant error fields before rounding."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if tuple(reader.fieldnames or ()) != FIELDS:
        raise ValueError("Unexpected weekly audit columns")
    outcomes, points = {}, {}
    for r in reader:
        if None in r or not all(r.values()):
            raise ValueError("Incomplete or extra weekly audit fields")
        day, model = date.fromisoformat(r["snapshot_date"]), r["model_name"]
        if day.isoformat() != r["snapshot_date"] or day.weekday() != 4:
            raise ValueError("Expected ISO Friday snapshots")
        if model not in MODELS or model in points.setdefault(day, {}):
            raise ValueError("Unexpected or duplicate model")
        actual, pipeline, forecast, bias, error = map(number, (
            r["actual_aed"], r["open_pipeline_aed"], r["forecast_aed"],
            r["bias_aed"], r["absolute_error_aed"]))
        deals, wins = int(r["deal_snapshots"]), int(r["wins_within_60d"])
        if min(actual, pipeline, forecast, error) < 0 or not 0 <= wins <= deals:
            raise ValueError("Invalid amount or deal count")
        residual = forecast - actual
        if max(abs(bias - residual), abs(error - abs(residual))) > Decimal("0.00001"):
            raise ValueError("Archived error does not reconcile")
        truth = (actual, pipeline, deals, wins)
        if outcomes.setdefault(day, truth) != truth:
            raise ValueError("Models disagree on observed outcomes or scope")
        points[day][model] = cents(forecast)
    if not points:
        raise ValueError("Weekly audit has no forecasts")
    weeks = []
    for day in sorted(points):
        if set(points[day]) != set(MODELS):
            raise ValueError("Missing forecast on shared date")
        if weeks and (day - weeks[-1].day).days != 7:
            raise ValueError("Missing weekly snapshot")
        weeks.append(Week(day, cents(outcomes[day][0]), points[day]))
    return weeks


def correction(errors):
    """Median of actual minus original stage forecast, to the nearest cent."""
    if not errors:
        return 0
    ordered = sorted(errors)
    n = len(ordered)
    twice = ordered[(n - 1) // 2] + ordered[n // 2]
    return (1 if twice >= 0 else -1) * ((abs(twice) + 1) // 2)


def interval(point, errors, level):
    if level not in LEVELS or len(errors) < MIN_HISTORY:
        raise ValueError("Unsupported level or insufficient mature history")
    rank = ((len(errors) + 1) * level + 99) // 100
    radius = sorted(map(abs, errors))[rank - 1]
    return {"rank": rank, "radius": radius, "low": max(0, point - radius),
            "high": point + radius}


def evaluate(bounds, actual, level):
    low, high = bounds["low"], bounds["high"]
    gap = max(low - actual, actual - high, 0)
    return {"outcome": "below" if actual < low else "above" if actual > high else "inside",
            "width": high - low, "score": high - low + gap * 200 // (100 - level)}


def replay(weeks):
    """Freeze each date's predictions before adding that date's eventual outcome."""
    models = (*MODELS, CORRECTED)
    issued, evidence, reports = [], [], []
    for w in weeks:
        count = sum(past.day + HORIZON <= w.day for past in weeks[:len(issued)])
        history = {name: [weeks[i].actual - issued[i][name] for i in range(count)]
                   for name in models}
        adjust = correction(history[BASE])
        points = dict(w.points)
        points[CORRECTED] = max(0, points[BASE] + adjust)
        issued.append(points)
        evidence.append({"date": w.day.isoformat(), "mature": (w.day + HORIZON).isoformat(),
                         "actual": w.actual, "points": points, "median_adjustment": adjust,
                         "mature_count": count})
        if count < MIN_HISTORY:
            continue
        for name in models:
            for level in LEVELS:
                for policy, errors in (("expanding", history[name]),
                                       ("frozen", history[name][:MIN_HISTORY])):
                    bounds = interval(points[name], errors, level)
                    reports.append({"date": w.day.isoformat(), "model": name, "level": level,
                                    "policy": policy, "n": len(errors),
                                    "last_input": weeks[len(errors)-1].day.isoformat(),
                                    "mature_through": (weeks[len(errors)-1].day + HORIZON).isoformat(),
                                    "point": points[name], "actual": w.actual, **bounds,
                                    **evaluate(bounds, w.actual, level)})
    if not reports:
        raise ValueError("Need at least 12 matured forecast errors before evaluation")
    return evidence, reports


def summarize(rows):
    n = len(rows)

    def mean(values):
        return (sum(values) * 2 + n) // (2 * n)

    return {"dates": n, **{key: sum(r["outcome"] == key for r in rows)
                           for key in ("below", "inside", "above")},
            "mae": mean(abs(r["point"] - r["actual"]) for r in rows),
            "width": mean(r["width"] for r in rows), "score": mean(r["score"] for r in rows)}


def study(raw):
    evidence, rows = replay(read_audit(raw))
    panels = []
    for model in (*MODELS, CORRECTED):
        for level in LEVELS:
            for policy in ("expanding", "frozen"):
                matches = [r for r in rows if (r["model"], r["level"], r["policy"])
                           == (model, level, policy)]
                panels.append({"model": model, "level": level, "policy": policy,
                               "summary": summarize(matches), "rows": matches})
    # Keep every starting offset. Each slice spaces scored dates 63 days apart.
    # These slices share calibration history and are not independent experiments.
    for panel in panels:
        rows = panel["rows"]
        panel["nonoverlap_slices"] = [
            {"first": rows[i]["date"], **summarize(rows[i::9])}
            for i in range(min(9, len(rows)))]
    return {"schema": 1, "currency": "AED", "unit": "fils", "horizon": HORIZON.days,
            "input_sha256": sha256(raw).hexdigest(), "min_history": MIN_HISTORY,
            "source": "synthetic_weekly_model_audit", "evidence": evidence, "panels": panels}


def main(argv=None):
    from .forecast_ranges_html import render
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, default=AUDIT, help="Synthetic weekly audit CSV")
    parser.add_argument("--output", type=Path, required=True, help="New output directory")
    args = parser.parse_args(argv)
    try:
        data = study(args.audit.read_bytes())
        html = render(data)
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output / "forecast-ranges.json").write_text(
            json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        (args.output / "forecast-ranges.html").write_text(html, encoding="utf-8")
    except (OSError, ValueError, InvalidOperation, csv.Error) as exc:
        parser.error(str(exc))
    print("Saved synthetic 60-day backtest in", args.output)
    for p in data["panels"]:
        if p["model"] == BASE:
            s = p["summary"]
            print(p["policy"], p["level"], "percent target,", s["inside"], "of", s["dates"], "inside")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
