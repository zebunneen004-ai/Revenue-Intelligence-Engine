# Different businesses: plan published in advance

**Status: planned, not run.** This page was committed before any test business was generated. Results will be published whichever way they fall.

## Question

The [method contest](method-contest.md) ran 60 copies of one simulated business. Does the flow model's small lead survive when the businesses differ in size, speed, win rate and deal value?

## The rival that matters

The main rival is **the plain average of pace and the recent chain**, the two strongest rivals last time. It needs no tuning. If the flow model cannot beat it, the average is the better recommendation, because it is easier to explain.

The other six methods are the same as before, with the same settings. One is new: win rates refreshed by stage and weeks in stage, over the last 26 completed weeks.

## The businesses

200 businesses, seeds 150001 to 150200. Six settings vary, spread evenly with a Latin hypercube:

| Setting | Range |
|---|---|
| Deals created over the simulation | 1,000 to 6,000 |
| Time in every stage | Half to twice the usual |
| Chance of moving on and winning | 0.5 lower to 0.5 higher, in log-odds |
| Spread of deal sizes | 0.4 to 1.2, in log units |
| How much longer large deals take | None, up to size to the power 0.3 |
| Strength of deal quality that the CRM cannot see | None, up to 1.5 times the usual |

The ranges are choices, not measurements of real companies.

## Five conditions

Each starts on the business's own change date.

| Condition | What happens |
|---|---|
| Stable | Nothing |
| Slowdown | The large slowdown from the method contest |
| Large deals slow | The largest fifth of deals run at 60% speed. The rest carry on |
| More losses | Deals are more likely to be lost, by 0.6 in log-odds. Speed does not change |
| Stop | Work runs at 10% speed for eight weeks, then resumes at once |

## Scoring

Error is the total gap between forecast and actual revenue after the change, as a share of that business's revenue. Each business counts the same, whatever its size. The main score averages the five conditions.

| Check | Pass mark |
|---|---|
| **Main: flow model against the average** | Lower error, with a 95% interval entirely below zero, and lower in at least 60% of businesses |
| Stable, against the original win rates | No more than 2% extra error |

Intervals resample whole businesses 5,000 times. Every other comparison is reported without a pass mark: each rival, bias, how many outcomes fall inside the 80% range, and a score that rewards narrow ranges and penalises misses.

**If the main check fails**, the documentation will recommend the average, and the app's method will be reconsidered.

## Known before the test

- **The flow model will do badly when only large deals slow.** It counts deals, not money, so a few slow large deals barely move its speed. In an earlier check its forecast was about 54% too high.
- It will also do badly in the stop, as it did [before](recovery.md). Recovery scenarios are the answer there, and they are not part of this test.
- Every method is still tested on a simulator built from stages. This test widens the range of businesses. It cannot show how the methods do on a real one.
- Early warning is left out, so that the test answers one question.

## Practice

The code was tried on seeds 149001 to 149040, a separate set. PRACTICE

## Before running it

1. This page and the script must be on GitHub, so the date is on record.
2. At least one day must pass.
3. Someone other than the author should read this page and try to break it.

Changes are allowed until then, if they are committed with a reason. After the first test business is generated, nothing changes.

## Run it

It takes about HOURS on two processor cores. If it stops, the same command carries on.

```bash
python scripts/robustness_study.py generate --set test --output results/robustness/weekly.csv
python scripts/robustness_study.py evaluate --input results/robustness/weekly.csv --output results/robustness/summary.json
```
