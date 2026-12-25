"""Forecast revenue from weekly deal flow between stages.

A pipeline is treated as a discrete-time multi-state model. Each open deal sits in a stage for
some number of weeks. Every week it can stay, move, be won or be lost. Win chances over the
horizon follow by stepping the weekly table forward.

Three things can change without waiting for the horizon to pass:
- how fast deals move forward, and how fast they are lost, against their history
- how much won deals close for, against their value the week before
"""
import numpy as np

STAGES, AGES = 4, 9  # weeks in stage 0 to 8, where 8 means eight or more
WON, LOST = STAGES, STAGES + 1
HORIZON_WEEKS = 60 / 7


def weekly_table(flows, prior=10.0):
    """Chance of each move by stage and age, steadied toward the stage's own average."""
    flows = np.asarray(flows, float)
    totals = flows.sum(-1, keepdims=True)
    stage = flows.sum(1, keepdims=True)
    size = stage.sum(-1, keepdims=True)
    # A stage never seen in history stays put, which forecasts nothing from it.
    average = np.divide(stage, size, out=np.zeros_like(stage), where=size > 0)
    for s in range(STAGES):
        if size[s, 0, 0] == 0:
            average[s, 0, s] = 1.0
    return (flows + prior * average) / (totals + prior)


def forward_mask():
    mask = np.zeros((STAGES, STAGES + 2), bool)
    for s in range(STAGES):
        mask[s, s + 1:WON + 1] = True
    return mask


FORWARD = forward_mask()


def expected_moves(table, counts):
    """Expected forward moves and losses this week for deals counted last week."""
    moves = np.asarray(counts, float)[..., None] * table
    return float((moves * FORWARD[:, None, :]).sum()), float(moves[..., LOST].sum())


def adjust(table, forward=1.0, lost=1.0):
    """Scale forward moves and losses. Whatever is left over stays in its stage. `forward` can hold one speed per stage."""
    out = table.copy()
    out *= np.where(FORWARD, np.reshape(forward, (-1, 1)), 1.0)[:, None, :]
    out[..., LOST] *= lost
    own = np.arange(STAGES)
    out[own, :, own] = 0.0
    leaving = out.sum(-1, keepdims=True)
    out /= np.maximum(leaving, 1.0)
    out[own, :, own] = 1.0 - out.sum(-1)
    return out


def win_chance(table, weeks=HORIZON_WEEKS):
    """Chance of winning within the horizon, by stage and age. Part weeks count pro rata."""
    whole, part = int(weeks), weeks - int(weeks)

    def back(value):
        """One week earlier: win now, or carry on from the next state."""
        stay = value[:, np.minimum(np.arange(AGES) + 1, AGES - 1)]
        nxt = np.einsum("sad,d->sa", table[..., :STAGES], value[:, 0])
        own = np.arange(STAGES)
        kept = table[own, :, own]
        return table[..., WON] + nxt - kept * value[:, :1] + kept * stay

    value = part * table[..., WON]
    for _ in range(whole):
        value = back(value)
    return value


def recent_ratio(observed, expected, window, prior):
    """Observed over expected in the last few weeks, steadied toward one."""
    o, e = observed[-window:], expected[-window:]
    return (sum(o) + prior) / (sum(e) + prior)


def filtered_ratio(observed, expected, memory, prior):
    """The same ratio from a discounted Poisson filter: old weeks fade and pull back toward one."""
    a = b = prior
    for o, e in zip(observed, expected):
        a = memory * a + (1 - memory) * prior + o
        b = memory * b + (1 - memory) * prior + e
    return a / b


# Chosen on development simulations and frozen before the published contest.
MEMORY, RATE_PRIOR, VALUE_WINDOW, CALENDAR_PRIOR = 0.9, 5.0, 8, 40.0
CLEARLY_OFF = 0.10  # how far past forecasts must have been off, in total, before later ones are corrected


def level(value, actual, table, first, horizon=HORIZON_WEEKS):
    """Revenue that arrived over revenue forecast, for every forecast whose 60 days were over by week `first`.

    Win chances are learned by counting deals. Where large deals win less often or more slowly, the forecast in money
    is too high by a similar share every week, and the history shows by how much. One number, never updated.
    Exactly 1 when history was less than 10% off, because correcting a small gap adds more error than it removes.
    """
    done = slice(0, first - int(np.ceil(horizon)) + 1)
    made = float((np.asarray(value, float)[done] * win_chance(table, horizon)).sum())
    came = float(np.asarray(actual, float)[done].sum())
    ratio = came / made if made > 0 and came > 0 else 1.0
    return ratio if abs(ratio - 1) >= CLEARLY_OFF else 1.0


def flow_model(opened, value, flows, won_before, won_final, first, horizon=HORIZON_WEEKS, calendar=None):
    """Forecast revenue within the horizon for every week from `first`.

    opened, value: open deals and their value, by week, stage and weeks in stage
    flows[t]: moves between week t and week t + 1, by stage, age and destination
    won_before, won_final: value of deals won in the week ending t, the week before and at close
    calendar: optional label per week, such as its place in the quarter

    A forecast for week t uses flows up to t - 1, so nothing later than week t is read.
    """
    opened, value, flows = (np.asarray(x, float) for x in (opened, value, flows))
    weeks, past = len(opened), first - 1
    table = weekly_table(flows[:past].sum(0))
    expected = np.array([expected_moves(table, opened[t]) for t in range(weeks)])
    observed = np.stack([(flows * FORWARD[None, :, None, :]).sum((1, 2, 3)), flows[..., LOST].sum((1, 2))], 1)
    if calendar is not None:
        # The move between t and t + 1 is seen at t + 1, so it takes that week's label.
        label = np.asarray(calendar)[np.minimum(np.arange(weeks) + 1, weeks - 1)]
        for name in np.unique(label):
            used = np.flatnonzero(label[:past] == name)
            factor = (observed[used].sum(0) + CALENDAR_PRIOR) / (expected[used].sum(0) + CALENDAR_PRIOR)
            expected[label == name] *= factor
    before, final = np.asarray(won_before, float), np.asarray(won_final, float)
    usual = final[:first].sum() / before[:first].sum()
    steady = before[:first].sum() / first  # one ordinary week of wins at the usual ratio
    out = []
    for t in range(first, weeks):
        forward, lost = (filtered_ratio(observed[:t, k], expected[:t, k], MEMORY, RATE_PRIOR) for k in (0, 1))
        recent = slice(t + 1 - VALUE_WINDOW, t + 1)
        price = (final[recent].sum() + steady * usual) / ((before[recent].sum() + steady) * usual)
        out.append(dict(forecast=float((value[t] * win_chance(adjust(table, forward, lost), horizon)).sum()) * price,
                        forward=forward, lost=lost, price=price))
    return out
