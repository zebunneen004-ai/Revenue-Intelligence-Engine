"""The New York test, checked on invented applications. No city data is needed."""
import csv
import json
from pathlib import Path
import sys
from urllib.parse import unquote

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import new_york_test as study  # noqa: E402


def save(path, rows):
    """Rows of job, self-certified, filed, assigned, approved, permitted, withdrawn on, cost."""
    out = pd.DataFrame("", range(len(rows)), study.COLUMNS)
    for i, (job, cert, filed, assigned, approved, issued, withdrawn, cost) in enumerate(rows):
        out.loc[i, ["job__", "professional_cert", "pre__filing_date", "assigned", "approved", "fully_permitted", "special_action_date", "special_action_status",
                    "initial_cost"]] = [job, cert, filed, assigned, approved, issued, withdrawn, "W" if withdrawn else "N", cost]
    out.to_csv(path, index=False)
    return path


def city(path, slow=0.25, n=9000):
    """Applications that wait random times, on a clock that runs slowly from 27 March to 7 June 2020."""
    rng = np.random.default_rng(1)
    days = pd.date_range("2015-01-01", "2021-12-31")
    work = np.cumsum(np.where((days >= study.CLOSED) & (days < study.REOPENED), slow, 1.0))
    filed = rng.integers(0, 6 * 365, n)
    later = lambda start, mean: np.minimum(np.searchsorted(work, work[start] + rng.exponential(mean, n)), len(days) - 1)
    assigned = later(filed, 14)
    approved = later(assigned, 30)
    ended = later(approved, 20)
    text, quits = days.strftime("%m/%d/%Y"), rng.random(n) < 0.12
    return save(path, [(str(i), "N", text[filed[i]], text[assigned[i]], text[approved[i]], "" if quits[i] else text[ended[i]],
                        text[ended[i]] if quits[i] else "", f"${c:.2f}") for i, c in enumerate(rng.lognormal(10.5, 1, n))])


def test_stages_by_hand(tmp_path):
    path = save(tmp_path / "j.csv", [
        ("1", "N", "01/02/2018", "01/09/2018", "01/16/2018", "01/23/2018", "", "$1,000.00"),
        ("1", "N", "01/02/2018", "01/09/2018", "01/16/2018", "01/23/2018", "", "$1,000.00"),
        ("2", "Y", "01/02/2018", "", "01/02/2018", "01/03/2018", "", "$50.00"),
        ("3", "N", "01/02/2018", "", "", "", "01/18/2018", "$5000000.00")])
    # The same job again with a later action, and a subdivision, which can never be permitted.
    table = pd.read_csv(path, dtype=str)
    table["latest_action_date"] = ["02/01/2018", "01/01/2018", "", ""]
    table.loc[1, "fully_permitted"] = ""
    extra = table.iloc[[0]].assign(job__="4", job_type="SC")
    pd.concat([table, extra]).to_csv(path, index=False)
    f = study.weekly_flows(study.load(path, "2018-12-31"), "2018-01-05", "2018-02-02")
    assert f["open"].sum((1, 2)).tolist() == [2, 2, 1, 0, 0]
    assert f["open"][0, 0].sum() == 2 and f["open"][1, 1].sum() == 1 and f["open"][2, 2].sum() == 1
    assert f["value"][0].sum() == 1000 + study.CAP
    assert f["actual"].tolist() == [1000, 1000, 1000, 0, 0] and f["won"].tolist() == [0, 0, 0, 1000, 0]


def test_applications_closed_without_progress_leave_the_pipeline(tmp_path):
    path = save(tmp_path / "j.csv", [("1", "N", "01/02/2018", "", "", "", "03/03/2018", "$10.00")])
    path.write_text(path.read_text(encoding="utf-8").replace(",W,", ",C,"), encoding="utf-8")
    assert study.load(path, "2018-12-31").ended.tolist() == [pd.Timestamp("2018-03-03")]


def test_nothing_after_the_last_day_is_seen(tmp_path):
    path = save(tmp_path / "j.csv", [("1", "N", "12/01/2018", "12/20/2018", "01/05/2019", "01/20/2019", "", "$10.00"), ("2", "N", "02/01/2019", "", "", "", "", "$10.00")])
    seen = study.load(path, "2018-12-31")
    assert len(seen) == 1 and seen.assigned.notna().all() and seen.approved.isna().all() and seen.issued.isna().all()


def test_the_link_asks_for_no_names_or_addresses():
    link = unquote(study.link())
    assert link.startswith("https://data.cityofnewyork.us/resource/ic3t-wcy2.csv?") and "'%/2015'" in link and "'%/2020'" in link
    assert not any(word in link for word in ("name", "house", "street", "phone", "license"))


def test_a_known_shutdown_is_found_and_a_steady_city_is_not(tmp_path):
    def result(slow):
        path = city(tmp_path / f"{slow}.csv", slow)
        from revenue_engine.recovery import usual_miss
        rows = study.run(path, "steady")
        pick = lambda by, k: [float(r[k]) for r in rows if r["by"] == by and r["phase"] == "scored"]
        miss = {by: usual_miss(pick(by, "flow"), pick(by, "actual")) for by in ("value", "number")}
        return study.evaluate(rows + study.run(path, "shutdown", miss))["verdict"]
    shut, calm = result(0.25), result(1.0)
    assert shut["a_slowdown_happened"] and shut["caution_in_time"] and shut["right_date_helps"] and shut["speed_in_the_first_8_weeks"] < 0.4
    assert not calm["a_slowdown_happened"] and calm["speed_in_the_first_8_weeks"] > 0.85


def test_a_file_without_the_right_columns_says_so(tmp_path):
    (tmp_path / "x.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Download it from the link"):
        study.load(tmp_path / "x.csv", "2018-12-31")


def test_published_results_match_the_archived_weeks():
    folder = ROOT / "results/new_york"
    with (folder / "weekly.csv").open(encoding="utf-8", newline="") as f:
        result = study.evaluate(list(csv.DictReader(f, strict=True)))
    assert result == json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    page, readme, verdict = (ROOT / "docs/new-york-test.md").read_text(encoding="utf-8"), (ROOT / "README.md").read_text(encoding="utf-8"), result["verdict"]
    inside, dated = verdict["share_inside_range"], verdict["right_date_against_flow"]
    assert f"| Holds 80% of outcomes, on both | {100 * inside['value']:.0f}% | {100 * inside['number']:.0f}% | **Fail** |" in page
    assert f"| {-100 * dated['value']:.0f}% less | {-100 * dated['number']:.0f}% less | Pass |" in page
    assert not verdict["range_holds"] and verdict["right_date_helps"] and verdict["caution_in_time"]
    for by, words in (("value", "by value"), ("number", "by number")):
        shut, calm = result[f"shutdown/{by}"]["error"], result[f"steady/{by}"]["error"]
        assert f"| All 40 Fridays, {words} | {100 * shut['original']:.1f}% | {100 * shut['flow']:.1f}% | |" in page
        assert f"| 2019, {words} | {100 * calm['original']:.1f}% | {100 * calm['flow']:.1f}% | |" in page
    speeds = json.loads((folder / "stage_speeds.json").read_text(encoding="utf-8"))
    for (_, row), bold in zip(speeds.items(), (True, True, False)):
        a, b, c = (f"{100 * v:.0f}%" for v in row.values())
        assert f"| {a} | {b} | {f'**{c}**' if bold else c} |" in page
    assert "63% to 72% less error" in page and "63% to 72% less error" in readme and "held 9 of 12 outcomes" in readme


def test_the_plan_describes_the_code():
    plan = (ROOT / "docs/new-york-protocol.md").read_text(encoding="utf-8")
    fridays = {k: len(pd.date_range(p[2], p[3], freq="7D")) for k, p in study.PERIODS.items()}
    assert f"{fridays['shutdown']} Fridays, 27 March to 25 December 2020" in plan and f"{fridays['steady']} Fridays, 4 January to 27 December 2019" in plan
    assert f"The download holds {len(study.COLUMNS)} columns" in plan and "within two years" in plan and study.OPEN_WEEKS == 104
