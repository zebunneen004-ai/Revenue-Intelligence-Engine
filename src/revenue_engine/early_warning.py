"""Raise a forecast caution when deals progress more slowly than their history predicts.

Each Friday, compare how many of last week's open deals moved forward with how many
normally would, given their stage and time in stage. A run of shortfalls opens a caution.
It closes once progress recovers. Uses only information visible on that Friday.
"""
from math import isfinite, sqrt


def shortfall(progressed, expected, variance):
    """Standardised weekly gap. Positive means fewer deals moved than expected."""
    if not (isfinite(expected) and isfinite(variance)) or progressed < 0 or expected <= 0 or variance <= 0:
        raise ValueError("Invalid weekly progress")
    return (expected - progressed) / sqrt(variance)


def recent_score(weekly, window):
    """Sum of the last `window` shortfalls, rescaled. None until enough weeks exist."""
    if window < 1:
        raise ValueError("Window must be positive")
    if any(not isfinite(z) for z in weekly):
        raise ValueError("Missing weekly signal")
    return [None if i + 1 < window else sum(weekly[i + 1 - window:i + 1]) / sqrt(window)
            for i in range(len(weekly))]


def caution(scores, open_at, close_at):
    """Open at or above one level and close below a lower one, so it does not flicker."""
    if not close_at < open_at:
        raise ValueError("The closing level must be below the opening level")
    state, active = [], False
    for s in scores:
        if s is not None:
            active = s >= (close_at if active else open_at)
        state.append(active)
    return state


def openings(state):
    """Weeks on which a new caution starts."""
    return [i for i, on in enumerate(state) if on and not (i and state[i - 1])]


# Chosen on development simulations and frozen before the published evaluation.
WINDOW, OPEN_AT, CLOSE_AT = 4, 2.4, 1.4
PACE_WINDOW = 8


def pace(progressed, expected, window=PACE_WINDOW):
    """Actual over expected deal progress in recent weeks. 0.8 means moving at 80% of normal."""
    if len(progressed) != len(expected) or any(e <= 0 for e in expected):
        raise ValueError("Invalid weekly progress")
    out = []
    for i in range(len(progressed)):
        first = max(0, i + 1 - window)
        out.append(sum(progressed[first:i + 1]) / sum(expected[first:i + 1]))
    return out


def monitor(progressed, expected, variance):
    """Apply the frozen rule. Returns one (caution, pace) pair per Friday."""
    weekly = [shortfall(*row) for row in zip(progressed, expected, variance, strict=True)]
    state = caution(recent_score(weekly, WINDOW), OPEN_AT, CLOSE_AT)
    return list(zip(state, pace(progressed, expected), strict=True))
