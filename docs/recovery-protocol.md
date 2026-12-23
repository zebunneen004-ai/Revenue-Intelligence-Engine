# Recovery scenarios: plan published in advance

This page was committed before the test businesses were generated. The result will be published whichever way it goes.

## Why

In a [real shutdown](permit-test.md), the flow model could see how fast work was moving but not when it would recover. No method can read that from past data. A manager may know it, or at least have a view: "legal is back on Monday", "the new process goes live in March".

So the tool stops pretending to know. When the caution opens, it gives one forecast for each recovery date: now, in 2, 4 or 6 weeks, or not within 60 days.

## Method

1. **Speed now:** moves seen over moves expected in the last two weeks, for forward moves and for losses.
2. **Scenarios:** the flow model's weekly table runs at today's speed until the recovery date, then at normal speed.
3. **Range:** from the lowest scenario to the highest, widened at each end by the flow model's usual miss. The usual miss is the share that 80% of its matured forecasts stayed within.

The code is in [`recovery.py`](../src/revenue_engine/recovery.py).

## Test

60 new simulated businesses, seeds 94001 to 94060. In each one the business clock slows to between 10% and 50% of normal, for 4 to 12 weeks. Every step still to come in every deal is delayed. Dates, depth and length differ by business.

- **Sudden:** normal speed returns at once.
- **Gradual:** normal speed returns over 8 weeks. The midpoint counts as the recovery date.

Weeks are scored when the caution is open and the closure has begun. Error is total absolute error as a share of revenue. Every mark must be met in both cases.

| Check | Pass mark |
|---|---|
| Scenario with the right recovery date, against the flow model | At least 25% less error, 95% interval below zero |
| Date wrong by two weeks, early or late, against the flow model | At least 10% less error, interval below zero |
| Date wrong by four weeks, against the flow model | Less error, interval below zero |
| Outcomes inside the scenario range | At least 80% |
| Width of the range | No more than 1.6 times the flow model's own 80% range |

Intervals resample whole businesses 5,000 times.

**The first check uses hindsight on purpose.** It asks what a correct date is worth. It does not claim the tool can find the date.

## Development

Settings were chosen on the 40 development businesses, seeds 71001 to 71040. Speed windows of 2, 3 and 4 weeks were compared, and 2 did best throughout. On those businesses, the right date cut error by 45% and 50%, and the range held 89% and 90% of outcomes. Lower development error is expected for settings chosen there.

## Limits known before the test

- The closures are simulated by slowing a clock. Real recoveries may never return to the old speed.
- Forward moves and losses slow together here. In the real shutdown, losses slowed less.
- San Francisco's permits prompted this idea, so they cannot test it. They will be shown as an illustration only.
