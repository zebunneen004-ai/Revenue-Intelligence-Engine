# Different businesses: plan published in advance

**Status: run once, on 25 December 2026. [Results](robustness-test.md).** This page was committed before any test business was generated. Only this line has changed since.

## Question

The [method contest](method-contest.md) ran 60 copies of one simulated business. Does the flow model's small lead survive when the businesses differ in size, speed, win rate and deal value?

## What practice already showed

Practice on 40 other businesses found a real weakness. **When businesses differ, the flow model runs about 20% too high even when nothing changes.** It learns win chances by counting deals. In these businesses large deals tend to be slower and a little harder to win, so a forecast in money comes out too high. By number of deals it is only 5% too high. By value it is 21% too high, and that rises from 10% to 31% as large deals get slower. The method contest could not show this, because every business in it treated large and small deals almost alike.

The fault is visible before forecasting starts. In every period of the history, forecasts ran 13% to 26% high. So there is a simple candidate:

> **Levelled flow model.** Add up every forecast in the history whose 60 days are over, and the revenue that followed. Divide one by the other, once, and multiply later forecasts by the result. If the history was less than 10% off, change nothing.

Four ways of choosing the history were tried in practice. The plainest, all of it, was kept, though one was slightly better.

**The 10% rule was added on 24 December 2026, before any test business was generated.** Without it, the correction made forecasts up to 2.6% worse on the 60 businesses from the method contest, where large and small deals behave alike and there is little to correct. With it, only 3 of those 60 are corrected and the cost is at most 0.8%. In practice most of the gain stays: 18.7% less error, against 19.4% without the rule. Ten percent is the level at which the app already warned that past forecasts leaned one way. No other value was tried.

## The rivals that matter

- **The plain average of pace and the recent chain**, the two strongest rivals last time. It needs no tuning and is easier to explain.
- **The same average, levelled in the same way.** Without it, the candidate would win only because it was corrected and its rival was not.

The other six methods are the same as before, with the same settings. One more is new: win rates refreshed by stage and weeks in stage, over the last 26 completed weeks.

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
| Flow model against the average | Lower error, with a 95% interval entirely below zero, and lower in at least 60% of businesses |
| **Levelled flow model against the flow model** | The same |
| **Levelled flow model against the levelled average** | The same |
| Each flow model in stable conditions, against the original win rates | No more than 2% extra error |

Intervals resample whole businesses 5,000 times. Every other comparison is reported without a pass mark: each rival, bias, how many outcomes fall inside the 80% range, and a score that rewards narrow ranges and penalises misses.

What follows from the results:

- **Both bold checks and the stable check pass:** the app moves to the levelled model, in a separate change that rebuilds the demo.
- **Levelling helps, but the levelled average does as well:** the simpler average is recommended.
- **Levelling does not help:** the app keeps its current method.

Until then the app's method stays as published. It shows how far past forecasts leaned, and warns when they ran at least 10% too high or too low.

## Known before the test

- **The flow model will do badly when only large deals slow.** It counts deals, not money, so a few slow large deals barely move its speed. In an earlier check its forecast was about 54% too high.
- It will also do badly in the stop, as it did [before](recovery.md). Recovery scenarios are the answer there, and they are not part of this test.
- Every method is still tested on a simulator built from stages. This test widens the range of businesses. It cannot show how the methods do on a real one.
- Early warning is left out, so that the test answers one question.

## Practice

The code was tried on seeds 149001 to 149040, a separate set. It shaped the candidate, so its results are not evidence. They are in [`practice.json`](../results/robustness/practice.json).

| Average error over the five conditions | Practice |
|---|---:|
| Original win rates | 52.8% |
| Average of pace and recent chain | 39.3% |
| Flow model | 36.0% |
| Rescaled by results | 34.4% |
| Levelled average | 30.7% |
| Levelled flow model | 29.3% |

The figures on how high forecasts ran are for the plain chain in stable conditions, in [`practice_bias.json`](../results/robustness/practice_bias.json). To work them out again, which takes about a minute:

```bash
python scripts/robustness_study.py explain
```

The cost on the contest businesses is in [`contest_cost.json`](../results/robustness/contest_cost.json). Those businesses had been used before, so this is not evidence either. It takes about three minutes to repeat with `python scripts/robustness_study.py cost`. The up to 2.6% without the rule came from an earlier version of the script and is not archived.

## Before running it

1. This page and the script must be on GitHub, so the date is on record.
2. At least one day must pass after the last change to the methods or the pass marks.
3. Someone other than the author should read this page and try to break it. On 24 December 2026 this stopped being a condition, because no reader had been found. If nobody has read it when the test runs, the result will say so.

Changes are allowed until then, if they are committed with a reason. After the first test business is generated, nothing changes.

## Run it

It takes about 20 minutes on two processor cores. If it stops, the same command carries on.

```bash
python scripts/robustness_study.py generate --set test --output results/robustness/weekly.csv
python scripts/robustness_study.py evaluate --input results/robustness/weekly.csv --output results/robustness/summary.json
```
