# A real shutdown: what the flow model could and could not do

**The flow model did not pass its main test. When San Francisco's building department closed in March 2020, it cut the original forecast's error by 41% by value but only 9% by number of permits, and neither gain can be told apart from luck. The early warning worked: it opened ten days after the closure, with no false alarm in 2019.**

The [plan](permit-protocol.md) was published in commit [`8508815`](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/commit/8508815bd5657b2a900764cb417dcc03db7865f4) before any permit after 2018 was scored.

![Weekly permit activity, and 60-day forecasts against what happened](../screenshots/permit-shutdown.png)

## Results against the pass marks

| Check | Pass mark | By value | By number | |
|---|---|---:|---:|---|
| Was there a slowdown? | 80% of normal speed or less | | 18% | Yes |
| **Main: against the original, shutdown** | ≤ −20%, interval below zero, on both | −41% (−72% to +45%) | −9% (−38% to +139%) | **Fail** |
| Against the recent chain, shutdown | Less error on both | −10% (−26% to +15%) | −15% (−28% to +12%) | Met, unproven |
| Against refreshed rates, shutdown | Less error on both | −2% (−28% to +91%) | −26% (−42% to +19%) | Met, unproven |
| Against the original, 2019 | ≤ +10% on both | +19% (−31% to +110%) | −26% (−55% to +4%) | **Fail** |
| Early warning, shutdown | Opens by 15 May 2020 | | 27 March 2020 | Pass |
| Early warning, 2019 | At most one | | None | Pass |

Percentages are the change in forecast error, with 95% intervals.

## Error for every method

| Full-review permits | Original | Rescaled | Refreshed | Chain | Recent chain | Pace | Flow |
|---|---:|---:|---:|---:|---:|---:|---:|
| Shutdown, by value | 67.4% | 54.5% | 40.3% | 64.2% | 44.2% | 53.5% | 39.6% |
| Shutdown, by number | 40.1% | 43.2% | 49.0% | 36.1% | 42.8% | 30.5% | 36.5% |
| 2019, by value | 14.1% | 20.1% | 16.9% | 13.6% | 17.0% | 16.0% | 16.9% |
| 2019, by number | 13.4% | 9.6% | 8.3% | 13.8% | 9.7% | 12.7% | 9.9% |

No method won everywhere. By number, plain pace beat the flow model during the shutdown.

## Why it failed

**This section was written after seeing the results.** It explains them and is not evidence for the method.

A 60-day forecast needs to know how fast work moves now, and how fast it will move for the next two months. The flow model measures the first and assumes the second stays the same. A closure breaks that assumption twice:

1. **At the start it reacted too slowly.** Work fell to about 18% of normal at once. The model fades old weeks by 10% at a time, so a month later it was still two-thirds too high.
2. **During the recovery it stayed too low.** By then it had learned the closed speed, just as offices reopened.

| Error by number of permits | Speed | Original | Flow | Flow, told the future speeds |
|---|---:|---:|---:|---:|
| Closed: 20 March to 8 May | 18% | 248.5% | 119.8% | 10.6% |
| Recovering: 15 May to 31 July | 63% | 35.9% | 36.1% | 7.1% |
| Slower than before: 7 August to 25 December | 80% | 12.3% | 24.7% | 21.1% |
| Whole window | | 40.1% | 36.5% | 16.0% |

The last column gives the same model the actual weekly speeds for the 60 days ahead. No real forecaster has those. Error falls from 36.5% to 16.0% by number and from 39.6% to 26.6% by value. **Not knowing the future speed explains over half of the miss by number, and a third by value.** The rest is the model itself, which stayed too low in the autumn even when told the speeds.

## What we learned

- **Knowing that something is wrong is easier than knowing the new number.** The caution opened within ten days. The corrected forecast was off by 120% on average from 20 March to 8 May.
- **After a sudden stop, one corrected number is the wrong output.** A better answer is a few forecasts, each tied to a stated reopening date. That was [built and tested next](recovery.md).
- **Simulated slowdowns were too kind.** They started once and stayed. The real one was far deeper, and activity was back to about 80% of normal by August.
- **One shock cannot rank the best methods,** as the plan warned. It also warned that a recovery would favour the original forecast. By number of permits it did from August, with half the flow model's error.

## Over-the-counter permits

These were reported without a pass mark. They have no stages to move through.

| Over the counter | Original | Rescaled | Refreshed | Chain | Recent chain | Pace | Flow |
|---|---:|---:|---:|---:|---:|---:|---:|
| Shutdown, by value | 31.8% | 36.2% | 47.3% | 19.5% | 31.2% | 40.7% | 28.8% |
| Shutdown, by number | 26.4% | 39.6% | 45.7% | 16.8% | 26.7% | 32.4% | 20.9% |
| 2019, by value | 45.4% | 9.1% | 45.5% | 36.2% | 35.2% | 45.0% | 35.9% |
| 2019, by number | 4.7% | 4.8% | 4.5% | 4.0% | 4.1% | 6.4% | 4.6% |

The plain chain, with no live correction, did best during the shutdown. Forecasts by value were poor even in 2019, because the few expensive permits behave differently from the many cheap ones.

## What this does not show

- Permits are not sales, and a city closing its offices is not a sales slowdown. Everyone knew the offices had closed, so the caution told nobody anything new here.
- It is one city and one shock. Forty-one overlapping forecasts hold only about five separate 60-day periods, which is why the intervals are so wide.
- Permits open for more than a year were counted as lost, as the plan said, because older ones are missing from the file. During a long closure some permits passed that age only because the office was shut. Part of what the flow model read as rising losses may be that rule.
- The file shows permits as they stand today, not as they were recorded at the time.

## Check it

The errors were recomputed with separately written code and matched. The weekly totals are in `results/permits/`.

```bash
python scripts/permit_test.py --weekly results/permits/weekly.csv
```

To start from the city's file, download it from [DataSF](https://data.sf.gov/d/i98e-djp9) with permits filed from 2016 to 2021, then:

```bash
python scripts/permit_test.py --permits i98e-djp9.csv --period steady shutdown --output build/weekly.csv
```
