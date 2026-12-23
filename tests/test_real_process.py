"""Hand-made applications for the real-data test. The licensed log is not needed."""
from datetime import date
from pathlib import Path
import runpy

STUDY = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/real_process_test.py"))
DAY = lambda d: date(2016, 3, d)
DEAL = ("Car", 5000.0, [(DAY(1), "A_Create Application"), (DAY(1), "A_Accepted"), (DAY(4), "A_Complete"),
                       (DAY(10), "A_Validating"), (DAY(12), "A_Incomplete"), (DAY(15), "A_Validating"),
                       (DAY(20), "A_Pending")],
        {"o1": (DAY(4), 6000.0), "o2": (DAY(9), 7000.0)}, "o1")


def test_state_uses_only_what_was_known_that_day():
    state = STUDY["state"]
    assert state(DEAL, date(2016, 2, 29)) is None
    assert state(DEAL, DAY(3)) == (0, 2, 5000.0)
    assert state(DEAL, DAY(5)) == (1, 1, 6000.0)
    assert state(DEAL, DAY(9)) == (1, 5, 7000.0)
    assert state(DEAL, DAY(13)) == (2, 1, 7000.0)
    assert state(DEAL, DAY(20)) is None


def test_outcome_is_the_accepted_offer():
    assert STUDY["outcome"](DEAL) == (DAY(20), 6000.0)
    assert STUDY["outcome"](DEAL[:2] + (DEAL[2][:-1],) + DEAL[3:]) == (None, 0.0)


def test_progress_needs_a_later_stage_or_a_win():
    advanced = STUDY["advanced"]
    assert advanced(DEAL, 1, DAY(10)) and not advanced(DEAL, 1, DAY(9))
    assert not advanced(DEAL, 3, DAY(12)) and advanced(DEAL, 3, DAY(20))
    lost = DEAL[:2] + ([(DAY(1), "A_Complete"), (DAY(8), "A_Denied")],) + DEAL[3:]
    assert not advanced(lost, 1, DAY(9))


def test_forecast_uses_no_information_from_the_future():
    """Changing everything after a Friday must leave that Friday's forecast alone."""
    cut = date(2016, 8, 5)
    deals = []
    for i in range(400):
        start = date.fromordinal(date(2016, 1, 4).toordinal() + i * 5 % 330)
        step = lambda n: date.fromordinal(start.toordinal() + n)
        end = "A_Pending" if i % 3 else "A_Cancelled"
        deals.append(("Car", 100.0 + i, [(start, "A_Create Application"), (step(2), "A_Complete"),
                                        (step(9), "A_Validating"), (step(16), end)], {"o": (step(2), 200.0 + i)}, "o"))
    trimmed = [(g, r, [s for s in st if s[0] <= cut], {k: v for k, v in of.items() if v[0] <= cut}, a)
               for g, r, st, of, a in deals if st[0][0] <= cut]
    known = lambda rows: [r[:-1] for r in rows if r[2] <= cut.isoformat()]
    split = STUDY["SPLIT"]
    assert known(STUDY["weekly_totals"](deals, "x", split)) == known(STUDY["weekly_totals"](trimmed, "x", split))
