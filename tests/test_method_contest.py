"""Tie the published contest figures to the archived forecasts."""
import csv
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/method_contest"
STUDY = runpy.run_path(str(ROOT / "scripts/contest_study.py"))
LOANS = runpy.run_path(str(ROOT / "scripts/contest_loans.py"))
SUMMARY = json.loads((RESULTS / "summary.json").read_text(encoding="utf-8"))
REPORT = (ROOT / "docs/method-contest.md").read_text(encoding="utf-8")
signed = lambda v: f"{100 * v:+.1f}%".replace("-", "−").replace("+", "")
pct = lambda v: f"{100 * v:.1f}%"


def test_summary_matches_the_archived_forecasts():
    assert STUDY["evaluate"](RESULTS / "forecasts.csv") == SUMMARY
    assert SUMMARY["businesses"] == 60 and all(c["passed"] for c in SUMMARY["checks"].values())


def test_every_published_check_and_scenario():
    labels = {"flow_against_pace": "Against pace", "flow_against_chain_recent": "Against the recent multi-state chain",
              "flow_against_refreshed": "Against refreshed win rates", "flow_against_chain": "Against the multi-state chain",
              "flow_against_results": "Against rescaling by past results",
              "large_slowdown_against_original": "Large slowdown, against the original",
              "discounting_against_original": "Discounting, against the original",
              "stable_against_original": "Stable, against the original"}
    for key, label in labels.items():
        c = SUMMARY["checks"][key]
        line = next(x for x in REPORT.splitlines() if x.startswith(f"| {label} |"))
        assert f"**{signed(c['value'])}**" in line
        assert " to ".join(signed(v) for v in c["interval_95"]) in line
    names = {"stable": "Stable", "seasonal": "Seasonal", "small": "Small slowdown", "medium": "Medium slowdown",
             "large": "Large slowdown", "seasonal_medium": "Seasonal and medium", "discount": "Discounting"}
    for arm, name in names.items():
        assert "| " + " | ".join([name, *(pct(SUMMARY["error"][arm][m]) for m in STUDY["METHODS"])]) + " |" in REPORT
    evidence = (ROOT / "docs/evidence.md").read_text(encoding="utf-8")
    assert f"by **{-100 * SUMMARY['checks']['large_slowdown_against_original']['value']:.0f}%**" in evidence


def test_loan_table_matches_the_archived_weeks():
    with (RESULTS / "loans.csv").open(encoding="utf-8", newline="") as f:
        result = LOANS["evaluate"](list(csv.DictReader(f)))
    assert result == json.loads((RESULTS / "loans_summary.json").read_text(encoding="utf-8"))
    for group, r in result.items():
        assert "| " + " | ".join([group, *(pct(r["error"][m]) for m in STUDY["METHODS"])]) + " |" in REPORT


def test_loan_flows_account_for_every_open_deal():
    from datetime import date
    day = lambda d: date(2016, 3, d)
    deal = ("Car", 50.0, [(day(1), "A_Create Application"), (day(8), "A_Complete"), (day(20), "A_Pending")],
            {"o": (day(8), 60.0)}, "o")
    split = dict(first=day(4), monitor=day(18), last=day(25))
    _, opened, value, flows, paid, actual, before, final = LOANS["weekly_flows"]([deal], split)
    assert opened.sum((1, 2)).tolist() == [1, 1, 1, 0] and flows.sum((1, 2, 3)).tolist() == [1, 1, 1, 0]
    assert value.sum((1, 2)).tolist() == [50, 60, 60, 0]
    assert flows[2, 1, 1, 4] == 1 and final.tolist() == [0, 0, 0, 60] and before.tolist() == [0, 0, 0, 60]
    assert paid.sum() == 3 and actual.tolist() == [60, 60, 60, 0]
