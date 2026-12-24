# When only signing stops

**A speed for each stage looked like the obvious fix for the range that failed in New York. It made ranges worse in general, so it was rejected. Instead the app now says when signing has almost stopped. On 120 new simulated businesses it said so in 94% of the ones where that was true, and never when nothing had changed.**

The plan, the rule and the pass marks were published in commit [`eb0f83c`](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/commit/eb0f83c2120a92d30529355350b96c4b20755806) before those businesses were generated.

## The problem

In [New York's shutdown](new-york-test.md) the recovery range was too high for the first three weeks. The early stages kept moving, and the last one, which ends in a win, almost stopped. The forecast uses one speed for all stages, so it expected too many wins.

## Tried and rejected: a speed for each stage

It was run on 60 simulated practice businesses, and on New York again. New York suggested the idea, so it cannot confirm it.

| | One speed | A speed for each stage |
|---|---:|---:|
| New York, outcomes inside the range | 9 of 12 | **11 of 12** |
| New York, error when given the true date, by number | **13.5%** | 18.8% |
| Simulated, only signing stops: outcomes inside | 93% | 96% |
| Simulated, only signing stops: range score (lower is better) | **1.59** | 1.67 |
| Simulated, every stage slows: range score | **1.89** | 1.92 |

The range score adds the width to a penalty for each miss, so a range cannot win by being wide. **Stage speeds repaired one event and made the ranges worse in general.** Using them for the low end of the range only gave almost the same scores. Steadying them more or less, at 2 or 10 instead of 5, did not change the answer.

The forecasts stay as they are.

## Added instead: say when signing has stopped

The app compares the last stage with the stages before it, over four weeks. It says signing has almost stopped when both are true:

- The last stage moves at half the speed of the others, or less.
- Chance alone would give so few moves less than once in 100, if it ran at their speed.

It appears only while the main caution is open. It needs at least one expected move a week from the last stage. It changes no forecast.

## The test, run once on 24 December 2026

120 new businesses, seeds 153001 to 153120, that [differ in size, speed and deal value](robustness-protocol.md#the-businesses). Each runs three ways: nothing changes, every stage slows alike, or signing drops to 5% to 25% of normal speed while earlier stages run at 60% to 100%. Closures last 4 to 12 weeks.

| Check | Pass mark | Result | 95% interval | |
|---|---:|---:|---:|---|
| Businesses flagged when only signing stops, by four weeks after reopening | ≥ 80% | **94%** | 90% to 98% | Pass |
| Businesses flagged when every stage slows alike | ≤ 10% | **2.5%** | 0% to 6% | Pass |
| Flags a year when nothing changes | ≤ 0.1 | **0** | | Pass |

The rejected idea was scored again on the same businesses, without a pass mark. The result was the same.

| | One speed | A speed for each stage | Change, 95% interval |
|---|---:|---:|---:|
| Only signing stops: range score | 1.55 | 1.62 | +2% to +7% |
| Only signing stops: error with the true date | 24.6% | 23.9% | −7% to +2% |
| Every stage slows: range score | 1.85 | 1.87 | +0.4% to +1.5% |

## What this does not show

- **The New York failure is explained, not fixed.** The range would still miss low there. In New York the message would first have appeared on 17 April, the last of the three weeks that missed.
- In practice, results did not fall below the range more often when the message was showing. It reports a fact about the last stage. It does not predict a miss.
- Signing stopped at once and restarted at once. A slow fade was not tested.

## Run it

```bash
python scripts/stage_speed_study.py generate --set test --output results/stage_speed/weekly.csv
python scripts/stage_speed_study.py evaluate --input results/stage_speed/weekly.csv --output results/stage_speed/summary.json
```
