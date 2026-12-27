"""Check the robustness study: its businesses, its scoring, its written plan and its published results."""
import csv
import json
from pathlib import Path
import sys

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import robustness_study as study  # noqa: E402


@pytest.mark.parametrize("name", study.SETS)
def test_every_setting_is_spread_evenly_over_its_range(name):
    first, count = study.SETS[name]
    drawn = [study.business(s) for s in range(first, first + count)]
    assert drawn[3] == study.business(first + 3)
    for setting, (low, high, multiplies) in study.VARIED.items():
        v = np.array([d[setting] for d in drawn], float)
        share = np.log(v / low) / np.log(high / low) if multiplies else (v - low) / (high - low)
        # One business in each equal slice. Whole numbers of deals can round across an edge.
        slices = np.bincount(np.clip((share * count).astype(int), 0, count - 1), minlength=count)
        assert (slices == 1).all() if setting != "n_opportunities" else slices.max() <= 2


def test_seeds_outside_both_sets_are_refused():
    with pytest.raises(ValueError, match="neither the practice set nor the test set"):
        study.business(93001)


def test_the_usual_shape_changes_nothing():
    from revenue_engine.simulate import generate
    cfg = yaml.safe_load((ROOT / "config/scale20k.yaml").read_text(encoding="utf-8"))
    cfg["simulation"]["n_opportunities"] = 60
    usual = generate(cfg)
    cfg["simulation"]["shape"] = {"stage_days": 1.0, "amount_sigma": 0.75, "hidden_quality": 1.0, "win_shift": 0.0,
                                  "large_deal_days": 0.0, "post_loss_shift": 0.0}
    same = generate(cfg)
    assert usual.stage_history.equals(same.stage_history) and usual.opportunities.equals(same.opportunities)
    cfg["simulation"]["shape"] = {"stage_days": 2.0}
    slower = generate(cfg)
    assert slower.stage_history.groupby("opportunity_id").size().mean() < usual.stage_history.groupby("opportunity_id").size().mean()
    cfg["simulation"]["shape"] = {"speed": 2.0}
    with pytest.raises(ValueError, match="Unknown shape setting"):
        generate(cfg)


def write(path, forecast):
    """Three businesses with revenue of 100 a week. forecast(seed, condition, method) gives a constant forecast."""
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(study.FIELDS)
        for seed in (149001, 149002, 149003):
            for c in study.CONDITIONS:
                w.writerows((seed, c, i, 100, *(forecast(seed, c, m) for m in study.METHODS)) for i in range(study.WEEKS))


def test_scoring_by_hand(tmp_path):
    path = tmp_path / "weekly.csv"
    write(path, lambda seed, c, m: {"flow": 110, "average": 80, "flow_levelled": 105, "average_levelled": 95}.get(m, 150))
    result = study.evaluate(path)
    assert result["set"].startswith("part of a set")
    assert result["error"]["stop"]["flow"] == 0.1 and result["bias"]["stop"]["average"] == -0.2
    checks = result["checks"]
    assert checks["flow_against_average"] == {"value": -0.5, "interval_95": [-0.5, -0.5], "share_of_businesses_better": 1.0, "passed": True}
    assert checks["levelled_against_flow"]["value"] == -0.5 and checks["levelled_against_flow"]["passed"]
    assert checks["levelled_against_levelled_average"]["value"] == 0 and not checks["levelled_against_levelled_average"]["passed"]
    assert checks["stable_flow_against_original"] == {"value": -0.8, "interval_95": [-0.8, -0.8], "passed": True}
    # The range is the forecast plus or minus its usual miss, so it always just reaches the outcome.
    assert result["inside_80_range"]["stable"]["flow"] == 1 and result["range_score"]["stable"]["flow"] == 0.2


def test_a_lead_in_too_few_businesses_does_not_pass(tmp_path):
    path = tmp_path / "weekly.csv"
    write(path, lambda seed, c, m: {"flow": 101 if seed == 149001 else 141, "average": 140}.get(m, 150))
    main = study.evaluate(path)["checks"]["flow_against_average"]
    assert main["value"] < 0 and main["share_of_businesses_better"] == pytest.approx(1 / 3, abs=1e-4)
    assert not main["passed"]


def test_unfinished_files_are_refused(tmp_path):
    path = tmp_path / "weekly.csv"
    write(path, lambda *_: 100)
    path.write_text("\n".join(path.read_text(encoding="utf-8").splitlines()[:-1]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Incomplete file"):
        study.evaluate(path)


def test_levelling_by_hand():
    """A tenth of deals are won from every stage each week, but only half the money arrives."""
    weeks, shape = study.contest.WEEKS, (4, 9)
    f = {k: np.zeros((weeks, *shape)) for k in ("open", "value", "paid")}
    f["flows"], f["actual"] = np.zeros((weeks, *shape, 6)), np.zeros(weeks)
    f["open"][:], f["value"][:] = 100, 1000
    for stage in range(4):
        f["flows"][:, stage, :, 4], f["flows"][:, stage, :, stage] = 10, 90
    chance = 1 - 0.9 ** 8 * (1 - 0.1 * 4 / 7)
    f["paid"][:] = 100 * chance
    f["actual"][:] = 4 * 9 * 1000 * chance / 2
    # Results that were not in when monitoring began must not count.
    f["actual"][study.contest.FIRST_MONITORED - 8:] = 1e9
    assert study.levels(f) == pytest.approx((0.5, 0.5))
    # A history less than 10% off is left alone.
    f["actual"][:] = 4 * 9 * 1000 * chance * 0.91
    assert study.levels(f) == (1.0, 1.0)


def test_the_app_corrects_exactly_as_the_study_does():
    from revenue_engine import flow_forecast as flow
    assert study.CLEARLY_OFF == flow.CLEARLY_OFF
    first = study.contest.FIRST_MONITORED
    f = {k: v.astype(float) for k, v in next(study.histories(149001))[1].items()}
    table = flow.weekly_table(f["flows"][:first - 1].sum(0))
    for share in (1.0, 0.7, 1.3):
        changed = {**f, "actual": f["actual"] * share}
        assert flow.level(f["value"], changed["actual"], table, first) == pytest.approx(study.levels(changed)[0], rel=1e-12)


def test_cost_figures_match_the_archive():
    cost = json.loads((ROOT / "results/robustness/contest_cost.json").read_text(encoding="utf-8"))
    plan = (ROOT / "docs/robustness-protocol.md").read_text(encoding="utf-8")
    assert f"only {cost['corrected']} of those {cost['businesses']} are corrected and the cost is at most {100 * max(cost['extra_error'].values()):.1f}%" in plan
    practice = json.loads((ROOT / "results/robustness/practice.json").read_text(encoding="utf-8"))
    assert f"{-100 * practice['checks']['levelled_against_flow']['value']:.1f}% less error, against 19.4%" in plan


def test_practice_figures_match_the_archive():
    practice = json.loads((ROOT / "results/robustness/practice.json").read_text(encoding="utf-8"))
    plan = (ROOT / "docs/robustness-protocol.md").read_text(encoding="utf-8")
    assert practice["set"] == "practice"
    for method, name in (("original", "Original win rates"), ("average", "Average of pace and recent chain"), ("flow", "Flow model"),
                         ("results", "Rescaled by results"), ("average_levelled", "Levelled average"), ("flow_levelled", "Levelled flow model")):
        assert f"| {name} | {100 * practice['overall_error'][method]:.1f}% |" in plan
    bias = json.loads((ROOT / "results/robustness/practice_bias.json").read_text(encoding="utf-8"))
    whole = lambda v: f"{100 * v:.0f}%"
    assert f"By number of deals it is only {whole(bias['by_number'])} too high. By value it is {whole(bias['by_value'])} too high" in plan
    assert (f"from {whole(bias['by_value_when_large_deals_are_barely_slower'])} to "
            f"{whole(bias['by_value_when_large_deals_are_much_slower'])} as large deals get slower") in plan
    history = bias["by_value_in_each_period_of_history"]
    assert f"forecasts ran {whole(min(history))} to {whole(max(history))} high" in plan
    assert abs(practice["bias"]["stable"]["flow"] - bias["by_value"]) < 0.01



def test_the_plan_describes_the_code():
    plan = (ROOT / "docs/robustness-protocol.md").read_text(encoding="utf-8")
    for first, count in study.SETS.values():
        assert f"seeds {first} to {first + count - 1}" in plan
    low, high, _ = study.VARIED["n_opportunities"]
    assert f"{low:,} to {high:,}" in plan and f"at {study.BIG_DEAL_SPEED:.0%} speed" in plan
    assert f"by {study.LOSS_SHIFT} in log-odds" in plan and f"at {study.STOP_SPEED:.0%} speed for eight weeks" in plan
    published = (ROOT / "results/robustness/summary.json").exists()
    assert published != ("Status: planned, not run" in plan)


def test_published_results_match_the_archive():
    archived = json.loads((ROOT / "results/robustness/summary.json").read_text(encoding="utf-8"))
    assert json.loads(json.dumps(study.evaluate(ROOT / "results/robustness/weekly.csv"))) == archived
    page = (ROOT / "docs/robustness-test.md").read_text(encoding="utf-8")
    minus = lambda v: f"{100 * v:.1f}%".replace("-", "−")
    for name, check in (("Flow model against the average", "flow_against_average"),
                        ("**Levelled flow model against the flow model**", "levelled_against_flow"),
                        ("**Levelled flow model against the levelled average**", "levelled_against_levelled_average"),
                        ("Flow model in stable conditions, against the original win rates", "stable_flow_against_original"),
                        ("Levelled flow model in stable conditions, against the original win rates", "stable_levelled_against_original")):
        line = next(x for x in page.splitlines() if x.startswith(f"| {name} |"))
        c = archived["checks"][check]
        assert minus(c["value"]) in line and " to ".join(map(minus, c["interval_95"])) in line
        assert line.endswith("| Pass |") == c["passed"]
    for name, method in (("Original win rates", "original"), ("Average of pace and recent chain", "average"), ("Flow model", "flow"),
                         ("Rescaled by results", "results"), ("Levelled average", "average_levelled"), ("**Levelled flow model**", "flow_levelled")):
        shares = [archived["error"][c][method] for c in study.CONDITIONS] + [archived["overall_error"][method]]
        assert f"| {name} | " + " | ".join(f"{100 * v:.1f}%" for v in shares) + " |" in page.replace("**30.5%**", "30.5%")
    evidence = (ROOT / "docs/evidence.md").read_text(encoding="utf-8")
    assert all(f"{100 * archived['overall_error'][m]:.1f}%" in evidence for m in ("flow", "flow_levelled", "average_levelled"))
