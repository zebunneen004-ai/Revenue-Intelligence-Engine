# Catching a failing forecast early

**When sales slowed sharply, the 60-day forecast ran 42% too high. Adjusting it for how quickly deals were moving cut its error by 36%, using only information available that week.**

All data is simulated. The rule, settings and pass marks were [published](early-warning-protocol.md) in commit [`edc8325`](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/commit/edc83255ab968f02b5014481e5bf513b5ff03c85) before the 60 test businesses were generated.

![Forecast error before and after pace adjustment in seven scenarios](../screenshots/early-warning.png)

On [200 differing businesses](large-deals.md) this caution was false 0.66 times a year, more often than the 0.40 below.

A later [method contest](method-contest.md) tested pace against established methods and produced a stronger model, which also handles discounting.

## The idea

A 60-day forecast cannot be marked for 60 days. Deal movement can be checked every Friday.

If a team normally moves 20 deals forward in a week and only 15 move, its pace is 0.75. A forecast built on old win rates does not know this. Multiplying the forecast by recent pace brings it back towards reality.

The method gives a manager two things:

- **A caution** when deals have progressed too slowly for several weeks, after allowing for deal stage, time in stage and the usual quarter-end rush.
- **A pace-adjusted forecast** beside the original.

## Results against the pass marks

| Check | Pass mark | Result | 95% interval | |
|---|---:|---:|---:|---|
| False cautions per year, stable | ≤ 1 | **0.40** | 0.24 to 0.58 | Pass |
| False cautions per year, seasonal | ≤ 1 | **0.65** | 0.47 to 0.87 | Pass |
| Large slowdowns flagged within 8 weeks | ≥ 80% | **83%** | 73% to 92% | Pass |
| Low misses, caution against clear | ≥ 1.5× | **1.74×** | 1.37× to 2.17× | Pass |
| Error after a large slowdown, pace-adjusted | ≤ −20% | **−36%** | −41% to −31% | Pass |
| Error in stable businesses, pace-adjusted | ≤ +5% | **−1%** | −6% to +5% | Pass |

The speed result is a narrow pass. Its interval includes values below 80%.

## Every scenario

| Scenario | Flagged within 8 weeks | Error, original | Error, adjusted | In 80% range, original | In 80% range, adjusted |
|---|---:|---:|---:|---:|---:|
| Large slowdown | 83% | 46% | **29%** | 62% | 80% |
| Medium slowdown | 45% | 33% | **27%** | 73% | 79% |
| Seasonal and medium | 33% | 29% | **24%** | 76% | 83% |
| Small slowdown | 18% | 26% | **24%** | 78% | 78% |
| Seasonal, no slowdown | 3% | 24% | 24% | 78% | 79% |
| Stable | 2% | 23% | 23% | 81% | 79% |
| Discounting | 2% | 37% | 37% | 74% | 73% |

Error is the total absolute gap between forecast and actual revenue, divided by actual revenue.

## Where it fails

**Discounting.** When deals moved at normal speed but closed 20% cheaper, the method saw nothing and corrected nothing. This was predicted in the protocol. Deal progress carries no information about price, so watch average deal value separately.

**Modest slowdowns.** Fewer than half of medium slowdowns were flagged within 8 weeks. With about 150 open deals, a modest drop looks much like ordinary variation. The [detection limits](detection-limits.md) show how team size changes this. The pace adjustment still helped, because it does not wait for a flag.

**Quiet periods.** With no slowdown, the adjustment made the forecast worse in 62% of stable businesses. The changes were small and the total error was level. In seasonal businesses without a slowdown, total error rose slightly, from 23.5% to 24.5%.

**Timing.** In the first four weeks after a large slowdown the adjustment helped little, cutting error from 44% to 40%. The gain grew after that.

## Is it better than waiting for results?

This comparison was added after the test, so treat it as exploratory. The alternative rescales each forecast by actual over forecast revenue across the last 8 completed 60-day results.

| Scenario | Original | Rescaled by past results | Pace-adjusted |
|---|---:|---:|---:|
| Large slowdown | 46% | 36% | **29%** |
| Medium slowdown | 33% | 31% | **27%** |
| Stable | 23% | 26% | **23%** |
| Discounting | 37% | **29%** | 37% |

Pace was better in every scenario except discounting. The two methods look at different things, so combining them is a sensible next test.

## What this does not prove

- The test businesses came from the same simulator as the development ones. This shows the method works on new businesses of that kind, not on a real sales team.
- In the simulator, a slowdown lowers deal movement and revenue together. Real slowdowns may not be so tidy.
- Real CRM stages are updated late or in batches. This test assumes neither. Speed cannot be read from month-end updates, so [the app now gives no forecast from them](outlook.md#what-it-needs). Scattered late updates still look like a slowdown.
- "Low misses" depends on the mix of stable and slowing businesses, which was set at half and half.

## Reproduce

Recalculate every figure in the first two tables from the [archived weekly data](../results/early_warning/weekly.csv). This needs only the Python standard library.

```bash
PYTHONPATH=src python scripts/early_warning_study.py evaluate --input results/early_warning/weekly.csv
```

To simulate the businesses again, install the project first. It takes a while.

```bash
python scripts/early_warning_study.py generate --first-seed 82001 --runs 60 --output build/weekly.csv
```

The published generation was interrupted after 293 of 420 runs and resumed with unchanged code. Each run depends only on its seed and scenario, and no results were examined until all 420 were complete.
