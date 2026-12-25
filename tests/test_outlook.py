"""The outlook command: same forecasts as the published study, and clear answers to untidy files."""
from datetime import date, timedelta
import json
from pathlib import Path
import re
import sys

import numpy as np
import pytest

from revenue_engine import outlook as o
from revenue_engine.flow_forecast import LOST, WON, flow_model, win_chance
from revenue_engine.outlook_html import money, render
from revenue_engine.recovery import scenarios, speed_now

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
STAGES = o.DEMO_STAGES
FRIDAY = date(2026, 1, 2)


@pytest.fixture(scope="module")
def demo():
    events, labels, notes = o.read_history(o.DEMO, STAGES)
    return events, labels, {**o.outlook(events, labels), "currency": "AED", "simulated": True, "notes": notes}


def save(tmp_path, body, head="Opportunity ID,Last Modified,To Stage,Amount"):
    path = tmp_path / "h.csv"
    path.write_text(head + "\n" + body, encoding="utf-8")
    return path


def test_the_command_reproduces_the_published_study(tmp_path, monkeypatch):
    """Send one test business through a CSV and compare every monitored Friday with the study's own code."""
    import contest_study as contest
    import make_outlook_demo as maker
    import recovery_study as study
    monkeypatch.chdir(ROOT)
    seed, first = 94003, contest.FIRST_MONITORED
    raw = study.slow_clock(maker.business(seed), study.weekly_speed(seed, "sudden"))
    maker.write(maker.history(raw), tmp_path / "h.csv")
    events, _, _ = o.read_history(tmp_path / "h.csv", STAGES)
    f = o.weekly(events, date(2023, 6, 2) + timedelta(weeks=contest.WEEKS - 1))
    skip = len(f["open"]) - contest.WEEKS
    expected = contest.count_flows(raw)
    for mine, theirs in (("open", "open"), ("value", "value"), ("flows", "flows"), ("actual", "actual"),
                         ("won_before", "won_before"), ("won_final", "won_final")):
        # The study starts counting on its first Friday, so wins in the week before are not in it.
        assert np.allclose(f[mine][skip + 1:], expected[theirs][1:], atol=0.01), mine
    f = {k: v[skip:].copy() for k, v in f.items() if k != "start"}
    f["won_before"][0], f["won_final"][0] = expected["won_before"][0], expected["won_final"][0]
    quarter = [o.quarter_week(date(2023, 6, 2) + timedelta(weeks=i)) for i in range(contest.WEEKS)]
    assert quarter == contest.quarter_weeks().tolist()
    s = o.signal(f, first, quarter)
    live = flow_model(f["open"], f["value"], f["flows"], f["won_before"], f["won_final"], first, calendar=quarter)
    archived = [r for r in study.rows_for(seed) if r[1] == "sudden"]
    for i, row in enumerate(archived):
        t = first + i
        speeds = [speed_now(s["seen"][k, :t], s["expected"][k, :t]) for k in (0, 1)]
        paths = scenarios(s["table"], f["value"][t], *speeds, live[i]["price"])
        assert int(s["state"][i]) == row[3]
        assert np.allclose([live[i]["forecast"], *paths], row[9:], atol=0.51)


def test_a_small_history_by_hand(monkeypatch):
    monkeypatch.setattr(o, "WARM_UP", 0)
    monkeypatch.setattr(o, "HISTORY", 1)
    monkeypatch.setattr(o, "WATCHED", 1)
    d = lambda n: FRIDAY + timedelta(days=n)
    f = o.weekly([("a", d(0), 2, 100.0), ("a", d(9), 3, 120.0), ("a", d(15), WON, 90.0),
                  ("b", d(3), 3, 50.0), ("b", d(16), LOST, 50.0)], d(21))
    assert f["open"].sum((1, 2)).tolist() == [1, 2, 2, 0]
    assert f["open"][1, 2, 1] == 1 and f["open"][2, 3, 0] == 1 and f["open"][2, 3, 1] == 1
    assert f["flows"][1, 2, 1, 3] == 1 and f["flows"][2, 3, 0, WON] == 1 and f["flows"][2, 3, 1, LOST] == 1
    assert (f["won_before"][3], f["won_final"][3]) == (120, 90)
    assert f["actual"].tolist() == [90, 90, 90, 0]


def test_large_deals_are_counted_by_hand(monkeypatch):
    monkeypatch.setattr(o, "WARM_UP", 0)
    monkeypatch.setattr(o, "HISTORY", 1)
    monkeypatch.setattr(o, "WATCHED", 1)
    monkeypatch.setattr(o, "FEWEST_LARGE", 0)
    d = lambda n: FRIDAY + timedelta(days=n)
    events = [e for i in range(7) for e in ((f"s{i}", d(0), 2, 10.0 + i), (f"s{i}", d(20), LOST, 10.0 + i))]
    events += [("big", d(0), 2, 500.0), ("big", d(8), 3, 500.0), ("next", d(0), 2, 400.0), ("next", d(20), WON, 400.0)]
    f = o.weekly(events, d(28))
    assert f["stays"][:, 0].max() == 3 and len(f["stays"]) == f["flows"].sum()  # the last Friday has no next move yet
    big, cut = o.largest(f, 3)
    assert 16 < cut <= 400
    assert big["flows"].sum((1, 2, 3)).tolist()[:4] == [2, 2, 2, 1]
    assert big["flows"][1, 2, 1, 3] == 1 and big["flows"][2, 2, 2, WON] == 1
    # When every deal is the same size there is no largest fifth.
    assert o.largest(o.weekly([(a, b, c, 5.0) for a, b, c, _ in events], d(28)), 3) is None
    # Values nobody filled in are not large either.
    assert o.largest(o.weekly([(a, b, c, 0.0) for a, b, c, _ in events], d(28)), 3) is None


def test_large_deals_that_stall_raise_their_own_caution(demo):
    """Freeze the largest deals from September. The count of all deals stays normal, and the new caution opens."""
    events, labels, base = demo
    friday, stop = date(2026, 10, 30), date(2026, 9, 18)
    before = o.outlook(events, labels, friday)
    assert not before["caution"] and not before["large_deals"]["caution"]
    big = {e[0] for e in events if e[3] >= before["large_deals"]["from"]}
    after = o.outlook([e for e in events if e[0] not in big or e[1] <= stop], labels, friday)
    assert after["large_deals"]["caution"] and after["large_deals"]["speed"] < 0.5
    assert "Large deals have slowed" in render({**base, **after}) and "Large deals have slowed" not in render({**base, **before})


def test_the_large_deal_study_runs_the_app_and_matches_its_archive():
    import importlib.util
    import json
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("large_deals_study", ROOT / "scripts/large_deals_study.py")
    study = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(study)
    folder = ROOT / "results/large_deals"
    summary = study.evaluate(folder / "weekly.csv")
    assert summary == json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    archived = (folder / "weekly.csv").read_text(encoding="utf-8").splitlines()[1:4]
    assert [",".join(map(str, r)) for r in study.rows_for(study.SETS["test"][0])] == archived


def test_signing_by_hand():
    normal, seen = np.tile([10.0, 10.0, 5.0], (6, 1)), np.tile([8, 6, 0], (6, 1))
    assert o.signing(seen, normal, 6) == {"stopped": True, "moved": 0, "expected": 20.0, "others": 0.7}
    seen[:, 2] = 2  # 8 moves against 14 expected at the others' speed: slower, but not half
    assert not o.signing(seen, normal, 6)["stopped"]
    even = np.tile([1, 1, 0], (6, 1))  # every stage has all but stopped, so the last one is not the odd one out
    assert not o.signing(even, normal, 6)["stopped"]
    assert o.signing(seen[:, 2:], normal[:, 2:], 6) is None and o.signing(seen, normal / 100, 6) is None


def test_the_report_says_when_signing_has_stopped(demo):
    _, _, data = demo
    assert data["caution"] and not data["signing"]["stopped"] and "Signing has" not in render(data)
    page = render({**data, "signing": {"stopped": True, "moved": 1, "expected": 19.2, "others": 0.71}})
    assert "Contract moved 1 deal in four weeks, against 19 expected, while earlier stages ran at 71% of normal" in page


def test_the_signing_study_matches_its_archive_and_page():
    import json
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import stage_speed_study as study
    folder, page = ROOT / "results/stage_speed", (ROOT / "docs/stage-speed.md").read_text(encoding="utf-8")
    result = study.evaluate(folder / "weekly.csv")
    assert result == json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    assert all(c["passed"] for c in result["warning"].values())
    assert f"| **{100 * result['warning']['flagged_when_signing_stops']['value']:.0f}%** |" in page
    archived = [r for r in (folder / "weekly.csv").read_text(encoding="utf-8").splitlines() if r.startswith("153001,")]
    assert [",".join(map(str, r)) for r in study.rows_for(153001)] == archived
    new_york = json.loads((ROOT / "results/new_york/by_stage.json").read_text(encoding="utf-8"))
    assert all(v["inside"] == 11 and v["weeks"] == 12 for v in new_york.values()) and f"{100 * new_york['number']['error_with_true_date']:.1f}%" in page


def test_forecasts_are_corrected_only_when_history_was_clearly_off(demo):
    """Win every deal for 40% less than its recorded amount. The caution must not change, and forecasts must follow the money."""
    events, labels, base = demo
    assert base["level"] == 1
    cheap = [(d, day, stage, amount * 0.6 if stage == WON else amount) for d, day, stage, amount in events]
    data = o.outlook(cheap, labels)
    f = o.weekly(cheap, date.fromisoformat(data["as_of"]))
    first = len(f["open"]) - o.WATCHED
    table = o.signal(f, first, [o.quarter_week(f["start"] + timedelta(weeks=i)) for i in range(len(f["open"]))])["table"]
    done = range(first - 8)
    made = sum(float((f["value"][t] * win_chance(table)).sum()) for t in done)
    assert data["level"] == pytest.approx(sum(f["actual"][t] for t in done) / made, abs=1e-4) and data["level"] < 0.9
    assert data["caution"] == base["caution"] and data["speed"] == base["speed"]
    assert "multiplied by" in render({**base, **data}) and "multiplied by" not in render(base)


def test_later_changes_never_alter_an_earlier_outlook(demo):
    events, labels, _ = demo
    friday = date(2026, 8, 14)
    whole = o.outlook(events, labels, friday)
    cut = o.outlook([e for e in events if e[1] <= friday], labels, friday)
    del whole["newest_change"], cut["newest_change"]
    assert whole == cut
    assert whole["as_of"] == friday.isoformat()


def test_demo_figures_and_report(demo):
    _, _, data = demo
    assert data["caution"] and data["caution_since"] == "2026-11-13"
    amounts = [s["forecast"] for s in data["scenarios"]]
    assert amounts == sorted(amounts, reverse=True)
    assert data["scenario_range"]["low"] < amounts[-1] and data["scenario_range"]["high"] > amounts[0]
    assert sum(s["open"] for s in data["stages"]) == data["open_deals"]
    page = render(data)
    assert "Simulated example" in page and "recovery date" in page and "<script" not in page
    assert not re.search(r"(?:src|href)=", page)
    assert (ROOT / "examples/v2/outlook.html").read_text(encoding="utf-8") == page


def test_calm_report_gives_one_number(demo):
    events, labels, base = demo
    page = render({**base, **o.outlook(events, labels, date(2026, 10, 30))})
    assert "moving at a normal pace" in page and "Planning range" in page and "by recovery date" not in page


def test_names_cannot_inject_markup(demo):
    _, _, data = demo
    stages = [{**data["stages"][0], "name": "<img src=x onerror=alert(1)>"}]
    page = render({**data, "stages": stages, "currency": "<b>"})
    assert "<img" not in page and "<b> " not in page


def test_untidy_but_usable_files(tmp_path):
    path = save(tmp_path, "D1;28/12/2025;Demo;AED 1,200,000.00\nD1;30/12/2025;Trial;\nD1;05/01/2026;Closed Won;1,000,000\n"
                          "D1;05/01/2026;Closed Won;900000\nD1;09/01/2026;Demo;5\n\nTotal\n", "Deal ID;Date;Stage;Amount")
    events, labels, notes = o.read_history(path, "Demo+Trial,Proposal", order="dmy")
    assert labels == ["Demo+Trial", "Proposal"]
    assert events == [("D1", date(2025, 12, 28), 2, 1_200_000.0), ("D1", date(2025, 12, 30), 2, 1_200_000.0),
                      ("D1", date(2026, 1, 5), WON, 900_000.0)]
    assert notes == {"rows": 5, "short_rows": 1, "blank_amounts": 1, "reopened": 0, "changes_after_closing": 1, "currency": "AED"}


@pytest.mark.parametrize("stamp", ["", " {}:00", "T{}:00:00.000Z"])
def test_the_order_of_rows_in_the_file_changes_nothing(tmp_path, stamp):
    """Many exports put the newest change first, and a deal can move and close on the same day."""
    moves = [("1", "2026-01-02", "Demo", 9), ("1", "2026-01-05", "Proposal", 9), ("1", "2026-01-05", "Closed Lost", 16),
             ("2", "2026-01-03", "Demo", 9), ("2", "2026-01-08", "Proposal", 10), ("2", "2026-01-08", "Closed Won", 11)]
    lines = [f"{deal},{day}{stamp.format(f'{hour:02}')},{stage},10" for deal, day, stage, hour in moves]
    forward = o.read_history(save(tmp_path, "\n".join(lines)), "Demo,Proposal")
    assert [e[2] for e in forward[0]] == [2, 3, LOST, 2, 3, WON] and forward[2]["reopened"] == 0
    assert o.read_history(save(tmp_path, "\n".join(lines[::-1])), "Demo,Proposal") == forward
    if stamp:
        shuffled = [lines[i] for i in (4, 0, 2, 5, 1, 3)]
        assert o.read_history(save(tmp_path, "\n".join(shuffled)), "Demo,Proposal") == forward


def test_the_demo_gives_the_same_forecast_newest_first(demo, tmp_path):
    head, *lines = o.DEMO.read_text(encoding="utf-8").splitlines()
    (tmp_path / "newest.csv").write_text("\n".join([head, *lines[::-1]]) + "\n", encoding="utf-8")
    events, labels, _ = o.read_history(tmp_path / "newest.csv", o.DEMO_STAGES)
    again = o.outlook(events, labels)
    assert again == {k: demo[2][k] for k in again}


@pytest.mark.parametrize("text, seconds", [("2026-01-02", None), ("2026-01-02 09:05", 32700), ("2026-01-02T09:05:07.120Z", 32707), ("1/2/2026, 12:30 AM", 1800),
                                           ("1/2/2026 4:00 PM", 57600)])
def test_times_are_read(text, seconds):
    assert o.time_of(text) == seconds


def wide(rows):
    """The same history as HubSpot exports it: one row per deal, with the day it entered each stage."""
    heads = [f'"Date entered ""{s} (Sales Pipeline)"""' for s in ("Discovery", "Contract Sent", "Closed Won", "Closed Lost")]
    return "Record ID,Deal Stage,Amount,Deal Currency Code,Create Date," + ",".join(heads) + "\n" + rows


def test_a_hubspot_export_reads_like_a_history_report(tmp_path):
    rows = ("1,Closed Won,500,AED,2026-01-01,2026-01-02,2026-01-09,2026-01-20,\n"
            "2,Closed Lost,70,AED,2026-01-01,2026-01-05,,,2026-01-05\n"
            "3,Discovery,40,AED,2026-01-01,2026-02-01,2026-01-15,,\n"
            "4,Discovery,10,AED,2026-01-01,,,,\n")
    path = tmp_path / "hubspot.csv"
    path.write_text(wide(rows), encoding="utf-8")
    events, labels, notes = o.read_history(path, "Discovery,Contract Sent")
    long = save(tmp_path, "1,2026-01-02,Discovery,500\n1,2026-01-09,Contract Sent,500\n1,2026-01-20,Closed Won,500\n2,2026-01-05,Discovery,70\n"
                          "2,2026-01-05,Closed Lost,70\n3,2026-01-15,Contract Sent,40\n3,2026-02-01,Discovery,40")
    assert (events, labels) == o.read_history(long, "Discovery,Contract Sent")[:2]
    assert (notes["currency"], notes["latest_amounts"], notes["no_stage_dates"]) == ("AED", 3, 1)
    # The API spells the same columns differently.
    path.write_text("hs_object_id,dealstage,amount,hs_v2_date_entered_discovery,hs_v2_date_entered_contractsent,hs_v2_date_entered_closedwon\n"
                    "1,closedwon,500,2026-01-02T09:00:00Z,2026-01-09T09:00:00Z,2026-01-20T09:00:00Z\n", encoding="utf-8")
    assert o.read_history(path, "Discovery,Contract Sent")[0] == events[:3]


@pytest.mark.parametrize("body, message", [
    (wide("1,Demo,5,AED,,2026-01-02,,,").replace("Contract Sent (Sales", "Contract Sent (Renewals").replace("2026-01-02,,,", "2026-01-02,2026-01-03,,"), "holds 2 pipelines"),
    (wide("1,Demo,5,AED,,2026-01-02,31/31/2026,,"), "Deal 1: "),
    (wide("1,Demo,5,AED,,2026-01-02,,,").replace("Discovery", "Scoping"), "Scoping")])
def test_a_hubspot_export_that_cannot_be_read_says_why(tmp_path, body, message):
    (tmp_path / "h.csv").write_text(body, encoding="utf-8")
    with pytest.raises(o.InputError, match=message):
        o.read_history(tmp_path / "h.csv", "Discovery,Contract Sent")


def test_a_formatted_report_with_titles_and_totals(tmp_path):
    body = "D1,2026-01-02,Demo,5\nD1,2026-01-09,Closed Won,6\n"
    plain = o.read_history(save(tmp_path, body), "Demo")
    path = tmp_path / "report.csv"
    head = save(tmp_path, body).read_text(encoding="utf-8").splitlines()[0]
    path.write_text(f'"Opportunity History"\n"Filtered By:"\n"  Show: All"\n\n{head}\n{body}\n"Grand Totals (2 records)","","","11"\n\n"Confidential"\n', encoding="utf-8")
    events, _, notes = o.read_history(path, "Demo")
    assert events == plain[0] and notes["short_rows"] == 2
    path.write_text(path.read_text(encoding="utf-8").replace("2026-01-09", "soon"), encoding="utf-8")
    with pytest.raises(o.InputError, match="Line 7: "):
        o.read_history(path, "Demo")


def test_currencies_are_never_mixed_or_relabelled(tmp_path, capsys):
    mixed = save(tmp_path, "D1,2026-01-02,Demo,USD 1000\nD2,2026-01-02,Demo,AED 1000")
    with pytest.raises(o.InputError, match=r"mixes currencies \(AED, USD\)"):
        o.read_history(mixed, "Demo")
    columns = save(tmp_path, "D1,2026-01-02,Demo,1000,USD\nD2,2026-01-02,Demo,$1000,", "Deal ID,Date,Stage,Amount,Currency")
    assert o.read_history(columns, "Demo")[2]["currency"] == "USD"
    assert o.read_history(save(tmp_path, "D1,2026-01-02,Demo,1000"), "Demo")[2]["currency"] is None
    demo = o.DEMO.read_text(encoding="utf-8").splitlines()
    dollars = tmp_path / "usd.csv"
    dollars.write_text("\n".join([demo[0], *(",".join([*r.split(",")[:3], "USD " + r.split(",")[3]]) for r in demo[1:])]), encoding="utf-8")
    args = ["--history", str(dollars), "--stages", STAGES]
    with pytest.raises(SystemExit):
        o.main([*args, "--currency", "AED", "--output", str(tmp_path / "a")])
    assert "The file is in USD but --currency says AED" in capsys.readouterr().err
    assert o.main([*args, "--output", str(tmp_path / "b")]) == 0
    assert "USD " in (tmp_path / "b/outlook.html").read_text(encoding="utf-8")


def test_markets_and_compressed_files(tmp_path):
    import gzip
    path = save(tmp_path, "D1,2026-01-02,Demo,5,Oman\nD1,2026-01-05,Demo,6,Qatar\nD2,2026-01-05,Demo,6,", "Deal ID,Date,Stage,Amount,Country")
    packed = tmp_path / "h.csv.gz"
    packed.write_bytes(gzip.compress(path.read_bytes()))
    found = {}
    events, labels, notes = o.read_history(packed, "Demo", markets=found)
    assert notes.pop("market_changes") == 1 and (events, labels, notes) == o.read_history(path, "Demo")
    assert found == {"D1": "Qatar", "D2": "No market"}


@pytest.mark.parametrize("body,options,message", [
    ("D1,03/04/2026,Demo,5", {}, "two ways"),
    ("D1,03/04/26,Demo,5", {}, "two ways"),
    ("D1,3 Foo 2026,Demo,5", {}, "not a real date"),
    ("D1,31/04/2026,Demo,5", {"order": "dmy"}, "not a real date"),
    ("D1,soon,Demo,5", {}, "Line 2: Cannot read the date"),
    ("D1,2026-01-02,Demo,five", {}, "Cannot read the amount"),
    ("D1,2026-01-02,Demo,TBC", {}, "Cannot read the amount"),
    ("D1,2026-01-02,Legal,5", {}, "Legal"),
    ("", {}, "No usable rows"),
])
def test_problems_are_explained(tmp_path, body, options, message):
    with pytest.raises(o.InputError, match=message):
        o.read_history(save(tmp_path, body), "Demo,Proposal", **options)


@pytest.mark.parametrize("text, order", [("2025-12-30", None), ("2025/12/30", None), ("30-Dec-25", None), ("30 December 2025", None),
                                         ("Dec 30, 2025", None), ("30/12/25", None), ("12/30/25", None), ("30.12.2025 14:05", None),
                                         ("30/12/2025", "dmy"), ("12/30/2025, 2:05 PM", "mdy")])
def test_dates_both_readers_accept(text, order):
    assert o.parse_day(text, order) == date(2025, 12, 30)


def test_a_reopened_deal_can_still_be_won(tmp_path):
    body = "D1,2026-01-05,Closed Lost,100\nD1,2025-12-01,Demo,100\nD1,2026-02-05,Demo,\nD1,2026-03-05,Closed Won,90\nD1,2026-04-05,Demo,90"
    markets = {}
    path = save(tmp_path, "\n".join(r + ",Oman" for r in body.split("\n")), "Deal ID,Date,Stage,Amount,Country")
    events, _, notes = o.read_history(path, "Demo", markets=markets)
    assert [(e[1], e[2], e[3]) for e in events] == [(date(2025, 12, 1), 3, 100.0), (date(2026, 1, 5), o.LOST, 100.0),
                                                    (date(2026, 2, 5), 3, 100.0), (date(2026, 3, 5), WON, 90.0)]
    assert len({e[0] for e in events}) == 2 and {markets[e[0]] for e in events} == {"Oman"}
    # A won deal that moves again is not a second sale.
    assert notes["reopened"] == 1 and notes["changes_after_closing"] == 1


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "cp1252"])
def test_files_saved_by_excel_are_read(tmp_path, encoding):
    path = tmp_path / "h.csv"
    path.write_bytes("Deal ID,Date,Stage,Amount\nD1,2026-01-02,Négociation,5".encode(encoding))
    assert o.read_history(path, "Négociation")[0][0][:2] == ("D1", date(2026, 1, 2))
    path.write_bytes(b"PK\x03\x04")
    with pytest.raises(o.InputError, match="Excel workbook"):
        o.read_history(path, "Demo")


def test_stages_updated_once_a_month_get_no_forecast():
    """Three weeks in four would look like a standstill, so no speed is better than a wrong one."""
    from calendar import monthrange
    from revenue_engine.app import DEMO, DEMO_STAGES, forecasts
    markets = {}
    events, labels, _ = o.read_history(DEMO / "stage-history.csv.gz", DEMO_STAGES, markets=markets)
    as_of = date(2026, 12, 18)
    prompt = forecasts(events, labels, markets, as_of)
    assert "withheld" not in prompt["all"] and not any(m.get("withheld") == "batches" for m in prompt["markets"].values())
    late, last = [], {}
    for deal, day, stage, amount in events:
        if deal in last and stage < WON:
            day = day.replace(day=monthrange(day.year, day.month)[1])
        day = last[deal] = max(day, last.get(deal, day))
        late.append((deal, day, stage, amount))
    guide = (ROOT / "docs/outlook.md").read_text(encoding="utf-8")
    now, then = (100 * o.batches(o.weekly(e, as_of)["flows"]) for e in (events, late))
    assert f"In the demo that share is {now:.0f}%, and with month-end updates it is {then:.0f}%" in guide and "more than 60%" in guide
    held = forecasts(late, labels, markets, as_of)
    assert held["all"]["withheld"] == "batches" and "updated in batches" in held["all"]["reason"]
    # The measure itself: three moves in one week of four against the same moves spread out.
    flows = np.zeros((53, 4, 9, 6))
    flows[:-1, 0, 0, 1] = 6
    flows[:, 0, 0, 0] = 50  # deals that stayed do not count
    assert o.batches(flows) == pytest.approx(0.25)
    flows[:-1, 0, 0, 1] = 0
    flows[3:-1:4, 0, 0, 1] = 24
    assert o.batches(flows) == 1.0
    assert o.batches(flows / 6) is None


def test_options_are_checked(tmp_path, capsys):
    with pytest.raises(o.InputError, match="No amount column"):
        o.read_history(save(tmp_path, "D1,2026-01-02,Demo", "Deal ID,Date,Stage"), "Demo")
    with pytest.raises(o.InputError, match="1 to 4 open stages"):
        o.stage_numbers("a,b,c,d,e", "Won", "Lost")
    with pytest.raises(o.InputError, match="listed twice"):
        o.stage_numbers("a,b,a", "Won", "Lost")
    events, labels, _ = o.read_history(save(tmp_path, "D1,2026-01-02,Demo,5\nD1,2026-03-02,Closed Won,5"), "Demo")
    with pytest.raises(o.InputError, match="at least 74 weeks"):
        o.outlook(events, labels)
    with pytest.raises(SystemExit):
        o.main(["--history", str(tmp_path / "h.csv"), "--output", str(tmp_path / "out")])
    assert "--stages" in capsys.readouterr().err


def test_missing_weeks_are_not_read_as_a_standstill(demo):
    events, labels, _ = demo
    with pytest.raises(o.InputError, match="The file ends on 2026-12-04"):
        o.outlook(events, labels, date(2026, 12, 25))


def test_command_writes_both_files(tmp_path, capsys):
    out = tmp_path / "report"
    assert o.main(["--demo", "--output", str(out)]) == 0
    assert "Caution is open" in capsys.readouterr().out
    assert json.loads((out / "outlook.json").read_text(encoding="utf-8"))["simulated"] is True
    with pytest.raises(SystemExit):
        o.main(["--demo", "--output", str(out)])


def test_money():
    assert [money(x) for x in (0, 950, 1500, 999_600, 1_234_000, 2.5e9)] == ["0", "950", "2k", "1.00M", "1.23M", "2.50bn"]


def test_every_way_to_a_forecast_refuses_the_same_small_market(tmp_path, capsys):
    """The app refused Qatar and this command forecast it."""
    import gzip
    from revenue_engine.app import DATES, DEMO, forecasts
    lines = gzip.decompress((DEMO / "stage-history.csv.gz").read_bytes()).decode().splitlines()
    path = tmp_path / "qatar.csv"
    path.write_text("\n".join([lines[0], *(x for x in lines if ",Qatar," in x)]), encoding="utf-8")
    markets = {}
    events, labels, _ = o.read_history(path, o.DEMO_STAGES, markets=markets)
    assert forecasts(events, labels, markets, date.fromisoformat(DATES[1]))["all"]["withheld"] == "small"
    with pytest.raises(SystemExit):
        o.main(["--history", str(path), "--stages", o.DEMO_STAGES, "--output", str(tmp_path / "out")])
    assert "A forecast needs about 10" in capsys.readouterr().err and not (tmp_path / "out").exists()


def test_a_history_without_wins_is_refused_with_a_reason(demo):
    events, labels, _ = demo
    for changed in ([(i, d, o.LOST if s == WON else s, v) for i, d, s, v in events], [(i, d, s, 0.0 if s == WON else v) for i, d, s, v in events]):
        with pytest.raises(o.InputError, match="Check the stage name given to --won"):
            o.outlook(changed, labels)


def test_steady_discounts_are_measured_and_stated(demo):
    """A small discount that was always there is only named. A larger one is also taken off, and the note says so."""
    events, labels, base = demo
    at = lambda share: {**base, **o.outlook([(i, d, s, v * share if s == WON else v) for i, d, s, v in events], labels)}
    small, large = at(0.94), at(0.8)
    assert large["closes_at"] == pytest.approx(0.8 * base["closes_at"], abs=1e-3)
    assert small["level"] == 1 and small["forecast"]["point"] == base["forecast"]["point"]
    assert large["forecast"]["point"] == pytest.approx(base["forecast"]["point"] * large["level"], rel=1e-3) and large["level"] < 0.9
    named = "Won deals close below their recorded amount"
    assert named in render(small) and "does not take that off" in render(small)
    assert named in render(large) and "already allows for this" in render(large) and "recorded amount" not in render(base)


@pytest.mark.parametrize("flip", [1, -1])
def test_one_day_without_times_does_not_undo_the_others(tmp_path, flip):
    rows = ["D1,2026-01-05 09:00,Demo,5", "D1,2026-01-05 16:00,Proposal,5"][::flip]
    events, _, _ = o.read_history(save(tmp_path, "\n".join([*rows, "D1,2026-01-12,Proposal,6"])), "Demo,Proposal")
    assert [e[2] for e in events] == [2, 3, 3]


def test_a_market_nobody_knew_yet_is_not_used(tmp_path):
    path = save(tmp_path, "D1,2026-01-02,Demo,5,Oman\nD1,2026-01-22,Demo,5,Qatar", "Deal ID,Date,Stage,Amount,Country")
    for until, market, moved in ((date(2026, 1, 21), "Oman", None), (date(2026, 1, 22), "Qatar", 1), (None, "Qatar", 1)):
        found = {}
        notes = o.read_history(path, "Demo", markets=found, until=until)[2]
        assert found == {"D1": market} and notes.get("market_changes") == moved


def test_dots_in_amounts_are_asked_about(tmp_path):
    read = lambda amounts, **k: [e[3] for e in o.read_history(save(tmp_path, "\n".join(f"D{i};2026-01-02;Demo;{a}" for i, a in enumerate(amounts)),
                                                                  "Deal ID;Date;Stage;Amount"), "Demo", **k)[0]]
    with pytest.raises(o.InputError, match="--decimal dot for 50"):
        read(["50.000", "7"])
    assert read(["50.000", "7"], decimal="dot") == [50, 7] and read(["50.000", "7"], decimal="comma") == [50_000, 7]
    assert read(["50.000", "7.50"]) == [50, 7.5] and read(["1.200.000,50"], decimal="comma") == [1_200_000.5]
    with pytest.raises(o.InputError, match="Add --decimal comma"):
        read(["1.200.000,50"])
