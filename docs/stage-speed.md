# When only signing stops

**Status: the plan below was committed before the 120 test businesses were generated.**

## The problem

In [New York's shutdown](new-york-test.md) the recovery range was too high for the first three weeks. The early stages kept moving, and the last one, which ends in a win, almost stopped. The forecast uses one speed for all stages, so it expected too many wins.

## Tried and rejected: a speed for each stage

It was run on 60 simulated businesses, and on New York again. New York suggested the idea, so it cannot confirm it.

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

## The test

120 new businesses, seeds 153001 to 153120, that [differ in size, speed and deal value](robustness-protocol.md#the-businesses). Each runs three ways: nothing changes, every stage slows alike, or signing drops to 5% to 25% of normal speed while earlier stages run at 60% to 100%. Closures last 4 to 12 weeks.

| Check | Pass mark |
|---|---|
| Businesses flagged when only signing stops, by four weeks after reopening | At least 80% |
| Businesses flagged when every stage slows alike | At most 10% |
| Flags a year when nothing changes | At most 0.1 |

On the 60 practice businesses it flagged 97%, 3% and none. The rule was not adjusted.

**If a check fails, the message is not added.**

The rejected idea is scored again on the same businesses. That is reported without a pass mark, and will not bring it back.

## Run it

```bash
python scripts/stage_speed_study.py generate --set test --output results/stage_speed/weekly.csv
python scripts/stage_speed_study.py evaluate --input results/stage_speed/weekly.csv --output results/stage_speed/summary.json
```
