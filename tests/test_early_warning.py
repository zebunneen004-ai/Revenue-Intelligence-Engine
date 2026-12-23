"""Hand-worked examples and invariants for the caution rule and pace adjustment."""
import json
from math import nan, sqrt
from pathlib import Path
import runpy

import pytest

from revenue_engine.early_warning import caution, monitor, openings, pace, recent_score, shortfall


def test_shortfall_is_positive_when_fewer_deals_move():
    assert shortfall(12, 20, 16) == 2
    assert shortfall(24, 20, 16) == -1


@pytest.mark.parametrize("bad", [(-1, 20, 16), (3, 0, 16), (3, 20, 0), (3, nan, 16)])
def test_invalid_weeks_are_rejected(bad):
    with pytest.raises(ValueError):
        shortfall(*bad)


def test_score_waits_for_a_full_window():
    assert recent_score([1, 1, 1, 1, 5], 4) == [None, None, None, 2, 4]
    with pytest.raises(ValueError):
        recent_score([1, nan], 1)


def test_caution_opens_high_and_closes_low():
    scores = [None, 2.3, 2.4, 1.5, 1.4, 1.39, 2.0, 2.5]
    state = caution(scores, 2.4, 1.4)
    assert state == [False, False, True, True, True, False, False, True]
    assert openings(state) == [2, 7]
    with pytest.raises(ValueError):
        caution(scores, 1, 1)


def test_pace_uses_only_recent_weeks():
    assert pace([10, 5, 5], [10, 10, 10], window=2) == [1, 0.75, 0.5]


def test_later_weeks_never_change_an_earlier_result():
    moved = [20, 18, 9, 8, 7, 9, 21, 25, 22, 19]
    expected, variance = [20.0] * 10, [16.0] * 10
    full = monitor(moved, expected, variance)
    for n in range(1, 11):
        assert monitor(moved[:n], expected[:n], variance[:n]) == full[:n]
    assert any(on for on, _ in full) and not full[-1][0]


def test_frozen_rule_opens_on_a_steady_shortfall():
    # Each week is 1.25 standard deviations short, so four weeks score 2.5.
    result = monitor([15] * 4, [20.0] * 4, [16.0] * 4)
    assert [on for on, _ in result] == [False, False, False, True]
    assert result[-1][1] == 0.75
    assert 4 * 1.25 / sqrt(4) == 2.5


ROOT = Path(__file__).resolve().parents[1]
STUDY = runpy.run_path(str(ROOT / "scripts/early_warning_study.py"))
SUMMARY = json.loads((ROOT / "results/early_warning/summary.json").read_text(encoding="utf-8"))


def test_published_summary_matches_the_archived_weeks():
    assert STUDY["evaluate"](ROOT / "results/early_warning/weekly.csv") == SUMMARY
    assert SUMMARY["businesses"] == 60 and all(c["passed"] for c in SUMMARY["checks"].values())


def test_published_figures_match_the_summary():
    report = (ROOT / "docs/early-warning.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    pct = lambda v: f"{100 * v:.0f}%"
    names = {"large": "Large slowdown", "medium": "Medium slowdown", "seasonal_medium": "Seasonal and medium",
             "small": "Small slowdown", "seasonal": "Seasonal, no slowdown", "stable": "Stable",
             "discount": "Discounting"}
    table = report.replace("*", "")
    for key, name in names.items():
        s = SUMMARY["scenarios"][key]
        row = [name] + [pct(s[k]) for k in ("flagged_within_8_weeks", "error", "adjusted_error",
                                            "coverage", "adjusted_coverage")]
        assert "| " + " | ".join(row) + " |" in table
    checks = SUMMARY["checks"]
    assert f"cut its error by {-100 * checks['error_change_after_large_slowdown']['value']:.0f}%" in report
    assert f"{pct(checks['large_slowdown_flagged_within_8_weeks']['value'])} of large slowdowns" in readme
    assert f"ran {pct(SUMMARY['scenarios']['large']['bias'])} too high" in report


def test_blind_spot_scenario_is_invisible_to_the_rule():
    """Discounting changes revenue only, so weekly signals must equal the stable run."""
    rows = {}
    with (ROOT / "results/early_warning/weekly.csv").open(encoding="utf-8") as f:
        for line in f:
            r = line.rstrip().split(",")
            rows.setdefault(r[1], []).append((r[0], *r[3:10], r[10]))
    stable, discount = rows["stable"], rows["discount"]
    assert [r[:-1] for r in stable] == [r[:-1] for r in discount]
    assert [r[-1] for r in stable] != [r[-1] for r in discount]
