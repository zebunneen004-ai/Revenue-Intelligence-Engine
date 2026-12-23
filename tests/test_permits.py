"""Made-up permits for the shutdown test. The city's file is not needed."""
import csv
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import permit_test as study  # noqa: E402

KIND = "new construction"
T = pd.Timestamp


def permits(*rows):
    names = ("kind", "filed", "approved", "issued", "ended", "value")
    return pd.DataFrame([dict(zip(names, (KIND, *r))) for r in rows]).astype(
        {c: "datetime64[ns]" for c in ("filed", "approved", "issued", "ended")})


def test_moves_between_stages():
    f = study.weekly_flows(permits(
        (T("2018-01-05 18:00"), T("2018-01-15"), T("2018-01-30"), None, 100.0),  # filed, approved, issued
        (T("2018-01-08"), T("2018-01-10"), T("2018-01-10"), None, 7.0),          # never open on a Friday
        (T("2018-01-04"), None, None, T("2018-01-11"), 50.0)), "2018-01-05", "2018-02-02")
    assert f["open"].sum((1, 2)).tolist() == [2, 1, 1, 1, 0]
    assert f["open"][2, 1, 0] == 1  # 19 January: approved four days ago
    assert f["flows"][0, 0, 0, 5] == 1  # withdrawn
    assert f["flows"][1, 0, 1, 1] == 1 and f["flows"][3, 1, 1, 4] == 1
    assert f["actual"].tolist() == [100, 100, 100, 100, 0]
    assert f["won"].tolist() == [0, 0, 0, 0, 100]


def test_permits_leave_after_a_year():
    f = study.weekly_flows(permits((T("2018-01-05"), None, None, None, 1.0)), "2018-01-05", "2019-02-01")
    assert f["open"].sum() == 52
    assert f["flows"][51, 0, 8, 5] == 1


def test_loading_hides_everything_after_the_last_day(tmp_path):
    source = tmp_path / "p.csv"
    head = "permit_number,permit_type_definition,filed_date,approved_date,issued_date,status,status_date,estimated_cost"
    source.write_text(head + """
1,new construction,2018-01-02,2018-02-01,2019-01-01T00:00:00,issued,2019-01-01,5000000
1,new construction,2018-01-02,2018-02-01,2019-01-01T00:00:00,issued,2019-01-01,5000000
2,new construction,2018-01-02,,,withdrawn,2018-12-31T23:00:00,10
3,new construction,2019-01-01,,,filed,2019-01-01,10
""", encoding="utf-8")
    p = study.load(source, "2018-12-31")
    assert len(p) == 2 and p.issued.isna().all() and p.approved.notna().sum() == 1
    assert p.ended.notna().tolist() == [False, True] and p.value.tolist() == [study.CAP, 10]


def crowd(n=3000, seed=1):
    rng = np.random.default_rng(seed)
    filed = T("2017-06-01") + pd.to_timedelta(np.sort(rng.uniform(0, 1100, n)), unit="D")
    approved = filed + pd.to_timedelta(rng.exponential(60, n), unit="D")
    return pd.DataFrame({"kind": KIND, "filed": filed, "approved": approved,
                         "issued": approved + pd.to_timedelta(rng.exponential(20, n), unit="D"),
                         "ended": pd.NaT, "value": rng.uniform(1, 100, n)}).astype({"ended": "datetime64[ns]"})


def test_forecasts_use_nothing_from_the_future():
    everything, first, cut = crowd(), 104, T("2020-04-10")
    known = everything[everything.filed < cut + pd.Timedelta(days=1)].copy()
    for c in ("approved", "issued"):
        known[c] = known[c].where(known[c] < cut + pd.Timedelta(days=1))
    a, b = (study.weekly_flows(p, "2018-01-05", "2020-06-26") for p in (everything, known))
    t = a["fridays"].get_loc(cut)
    x, y = study.forecasts(a, first), study.forecasts(b, first)
    for m in study.METHODS:
        assert np.allclose(x[m][:t - first + 1], y[m][:t - first + 1]), m
    assert not np.allclose(a["actual"], b["actual"])


def test_verdict_needs_both_measures():
    side = lambda change, high: {"flow_against": {m: [change, -0.5, high] for m in study.METHODS[:-1]},
                                 "speed": {"first_8_weeks": 0.5}, "warning": {"opened": ["2020-04-03"]}}
    good, lucky, steady = side(-0.3, -0.1), side(-0.3, 0.1), side(0.05, 0.3)
    result = lambda second: {"shutdown/review/value": good, "shutdown/review/permits": second,
                             "steady/review/value": steady, "steady/review/permits": steady}
    assert study.judge(result(good))["shutdown_against_original"] == "supports"
    assert study.judge(result(lucky))["shutdown_against_original"] == "mixed"
    assert study.judge(result(good))["steady_against_original"]


def percent(x):
    return f"{100 * x:.1f}%"


def test_plan_matches_its_archived_checks():
    text = (ROOT / "docs/permit-protocol.md").read_text(encoding="utf-8")
    power = json.loads((ROOT / "results/permits/power.json").read_text(encoding="utf-8"))
    for name, p in power.items():
        if isinstance(p, dict):
            cells = (name, percent(p["error"]["original"]), percent(p["error"]["flow"]), f"{100 * p['main_mark_met']:.0f}%",
                     f"{100 * p['flow_ahead']['chain_recent']:.0f}%", f"{100 * p['flow_ahead_with_interval']['chain_recent']:.0f}%")
            assert "| " + " | ".join(cells) + " |" in text
    with (ROOT / "results/permits/practice.csv").open(encoding="utf-8", newline="") as f:
        practice = study.evaluate(list(csv.DictReader(f, strict=True)))
    for by, label in (("value", "By value"), ("permits", "By number")):
        error = practice[f"practice/review/{by}"]["error"]
        assert "| " + " | ".join([label, *(percent(error[m]) for m in study.METHODS)]) + " |" in text


def change(result, rival):
    value, low, high = result["flow_against"][rival]
    return f"{100 * value:+.0f}% ({100 * low:+.0f}% to {100 * high:+.0f}%)".replace("-", "\u2212")


def test_published_results_match_the_archived_weeks():
    with (ROOT / "results/permits/weekly.csv").open(encoding="utf-8", newline="") as f:
        result = study.evaluate(list(csv.DictReader(f, strict=True)))
    result["verdict"] = study.judge(result)
    assert result == json.loads((ROOT / "results/permits/summary.json").read_text(encoding="utf-8"))
    text = (ROOT / "docs/permit-test.md").read_text(encoding="utf-8")
    names = {"steady": "2019", "shutdown": "Shutdown"}
    for period, name in names.items():
        for group in study.GROUPS:
            for by, label in (("value", "by value"), ("permits", "by number")):
                error = result[f"{period}/{group}/{by}"]["error"]
                assert "| " + " | ".join([f"{name}, {label}", *(percent(error[m]) for m in study.METHODS)]) + " |" in text
    for period, rival in (("shutdown", "original"), ("shutdown", "chain_recent"), ("shutdown", "refreshed"), ("steady", "original")):
        cells = (change(result[f"{period}/review/{by}"], rival) for by in ("value", "permits"))
        assert "| " + " | ".join(cells) + " |" in text
    assert result["shutdown/review/permits"]["warning"]["opened"][0] == "2020-03-27"
    assert result["steady/review/permits"]["warning"]["opened"] == []


def test_after_the_fact_table():
    text = (ROOT / "docs/permit-test.md").read_text(encoding="utf-8")
    after = json.loads((ROOT / "results/permits/after_the_fact.json").read_text(encoding="utf-8"))
    for name, part in after["permits"].items():
        speed = f"{100 * part['speed']:.0f}%" if "speed" in part else ""
        cells = [name, speed, *(percent(part["error"][m]) for m in ("original", "flow", "known_speeds"))]
        assert "| " + " | ".join(cells).replace("|  |", "| |") + " |" in text
    whole = after["value"]["Whole window"]["error"]
    assert f"from {percent(whole['flow'])} to {percent(whole['known_speeds'])} by value" in text
