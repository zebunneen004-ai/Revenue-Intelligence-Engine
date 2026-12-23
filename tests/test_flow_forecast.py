"""Hand-worked checks for the multi-state flow model."""
import numpy as np
import pytest

from revenue_engine.flow_forecast import (AGES, FORWARD, LOST, STAGES, WON, adjust, expected_moves, filtered_ratio,
                                          flow_model, recent_ratio, weekly_table, win_chance)


def simple(win=0.1, lose=0.2, step=0.3):
    """Three early stages step forward. The last one wins or loses. Age plays no part."""
    t = np.zeros((STAGES, AGES, STAGES + 2))
    for s in range(STAGES):
        t[s, :, WON if s == STAGES - 1 else s + 1] = win if s == STAGES - 1 else step
        t[s, :, LOST] = lose
        t[s, :, s] = 1 - t[s].sum(-1)
    return t


def test_win_chance_matches_matrix_powers_when_age_is_irrelevant():
    t = simple()
    m = np.zeros((STAGES + 2, STAGES + 2))
    m[:STAGES] = t[:, 0]
    m[WON, WON] = m[LOST, LOST] = 1
    for weeks in (1, 4, 9):
        expected = np.linalg.matrix_power(m, weeks)[:STAGES, WON]
        assert np.allclose(win_chance(t, weeks), expected[:, None])
    # The part week comes last: win in week one, or survive it and win in half of week two.
    assert np.allclose(win_chance(t, 1.5)[-1], 0.1 + 0.7 * 0.5 * 0.1)


def test_age_advances_while_a_deal_waits():
    t = simple(win=0.0)
    t[-1, 2, WON], t[-1, 2, STAGES - 1] = 0.8, 0.0
    # A new deal waits two weeks, surviving a 20% loss chance each time, then wins with 80%.
    assert win_chance(t, 3)[-1, 0] == pytest.approx(0.8 ** 2 * 0.8)
    assert win_chance(t, 2)[-1, 0] == 0


def test_table_rows_are_probabilities_and_sparse_ages_lean_on_the_stage():
    flows = np.zeros((STAGES, AGES, STAGES + 2))
    flows[0, 0, 1], flows[0, 0, 0] = 30, 70
    t = weekly_table(flows)
    assert np.allclose(t.sum(-1), 1)
    assert t[0, 5, 1] == pytest.approx(0.3)
    assert t[2, 0, 2] == 1  # never observed, so it predicts no win


def test_adjust_scales_moves_and_keeps_probabilities():
    t = simple()
    a = adjust(t, forward=0.5, lost=1.5)
    assert np.allclose(a.sum(-1), 1) and (a >= 0).all()
    assert np.allclose(a[0, :, 1], 0.15) and np.allclose(a[0, :, LOST], 0.3)
    assert np.allclose(adjust(t), t)
    extreme = adjust(t, forward=50)
    assert np.allclose(extreme.sum(-1), 1) and (extreme >= -1e-12).all()


def test_ratios_start_at_one_and_follow_the_evidence():
    assert recent_ratio([], [], 8, 5) == 1 and filtered_ratio([], [], 0.9, 5) == 1
    assert filtered_ratio([8] * 80, [10] * 80, 0.9, 5) == pytest.approx((5 + 80) / (5 + 100), abs=1e-3)
    assert recent_ratio([0, 9], [100, 10], 1, 0) == 0.9


def portfolio(rng, weeks=60):
    """Random but consistent weekly flows."""
    t = simple()
    opened = rng.integers(5, 15, (weeks, STAGES, AGES))
    flows = np.array([[[rng.multinomial(n, t[s, a]) for a, n in enumerate(row)] for s, row in enumerate(week)]
                      for week in opened])
    before = rng.uniform(80, 120, weeks)
    return opened, opened * 100.0, flows, before, before * 0.9


def test_no_later_week_changes_an_earlier_forecast():
    data = portfolio(np.random.default_rng(1))
    label = np.arange(60) % 4
    full = flow_model(*data, first=40, calendar=label)
    cut = 50
    changed = [np.array(x, float) for x in data]
    for x in changed[:2] + changed[3:]:
        x[cut + 1:] *= 7
    changed[2][cut:] *= 7  # flows[t] ends at week t + 1
    later = flow_model(*changed, first=40, calendar=label)
    assert later[:cut - 39] == full[:cut - 39]
    assert later[cut - 38:] != full[cut - 38:]


def test_model_notices_slower_deals_and_lower_prices():
    opened, value, flows, before, final = portfolio(np.random.default_rng(2))
    slow = flows.astype(float)
    slow[45:] = np.where(FORWARD[None, :, None, :], slow[45:] * 0.5, slow[45:])
    base = flow_model(opened, value, flows, before, final, first=40)[-1]
    slowed = flow_model(opened, value, slow, before, final, first=40)[-1]
    assert slowed["forward"] < 0.7 < base["forward"] and slowed["forecast"] < 0.75 * base["forecast"]
    cheaper = final.copy()
    cheaper[45:] *= 0.8
    assert flow_model(opened, value, flows, before, cheaper, first=40)[-1]["price"] < 0.86 < base["price"]


def test_expected_moves_by_hand():
    counts = np.zeros((STAGES, AGES))
    counts[0, 0], counts[3, 4] = 10, 20
    assert expected_moves(simple(), counts) == (pytest.approx(10 * 0.3 + 20 * 0.1), pytest.approx(30 * 0.2))
