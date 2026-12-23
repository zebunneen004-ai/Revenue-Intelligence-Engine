"""Forecast revenue under stated recovery dates, for use after deal movement suddenly drops.

A forecast has to assume how fast deals will move for the whole horizon. After a sudden stop, nobody can read
that off the data. This keeps the flow model's stage-by-stage arithmetic, measures the speed right now from the
last few weeks, and asks when it returns to normal. Each answer gives one forecast.
"""
import numpy as np

from .flow_forecast import AGES, HORIZON_WEEKS, STAGES, WON, adjust

SPEED_WEEKS, SPEED_PRIOR = 2, 5.0  # chosen on development simulations, frozen before the published test
BACK_IN = (0, 2, 4, 6, None)       # weeks until normal speed; None means not within the horizon


def speed_now(observed, expected, weeks=SPEED_WEEKS, prior=SPEED_PRIOR):
    """Moves seen over moves expected in the last few weeks, steadied toward one."""
    if len(observed) != len(expected) or not len(observed):
        raise ValueError("Need matching weekly moves")
    return (sum(observed[-weeks:]) + prior) / (sum(expected[-weeks:]) + prior)


def win_chance_along(table, speeds, horizon=HORIZON_WEEKS):
    """Chance of winning within the horizon when each coming week has its own (forward, lost) speed."""
    whole, part = int(horizon), horizon - int(horizon)
    if len(speeds) < whole + (part > 0):
        raise ValueError("Need a speed for every week of the horizon")
    own = np.arange(STAGES)
    chance = part * adjust(table, *speeds[whole])[..., WON] if part else np.zeros((STAGES, AGES))
    for forward, lost in reversed(speeds[:whole]):
        step = adjust(table, forward, lost)
        older = chance[:, np.minimum(np.arange(AGES) + 1, AGES - 1)]
        onward = np.einsum("sad,d->sa", step[..., :STAGES], chance[:, 0])
        chance = step[..., WON] + onward + step[own, :, own] * (older - chance[:, :1])
    return chance


def scenarios(table, value, forward, lost, price=1.0, back_in=BACK_IN, horizon=HORIZON_WEEKS):
    """One revenue forecast per recovery date, in the order given."""
    weeks = int(np.ceil(horizon))
    out = []
    for back in back_in:
        slow = weeks if back is None else back
        path = [(forward, lost) if w < slow else (1.0, 1.0) for w in range(weeks)]
        out.append(float((np.asarray(value, float) * win_chance_along(table, path, horizon)).sum()) * price)
    return out


def usual_miss(forecasts, actuals, level=0.8, least=12):
    """The size of miss, as a share of the forecast, that `level` of matured forecasts stayed within."""
    misses = sorted(abs(a - f) / f for f, a in zip(forecasts, actuals, strict=True) if f > 0)
    if len(misses) < least:
        return None
    return misses[min(len(misses), int(np.ceil((len(misses) + 1) * level))) - 1]


def scenario_range(forecasts, miss):
    """From the lowest scenario less the usual miss to the highest plus the usual miss."""
    return max(0.0, min(forecasts) * (1 - miss)), max(forecasts) * (1 + miss)
