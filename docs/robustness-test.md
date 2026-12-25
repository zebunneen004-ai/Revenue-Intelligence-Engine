# 200 different businesses: the correction passed

**On 200 simulated businesses that differ in size, speed, win rate and deal value, scaling the forecast to its own past results cut its error by 20%. All five pass marks were met. The error that remains is still large: 30% on average, and 24% when nothing changes.**

The [plan](robustness-protocol.md) and pass marks were last changed in commit [`911d673`](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/commit/911d673), more than a day before the first test business was generated. The test was run once, on 25 December 2026. **Nobody other than the author read the plan first.**

## What was tested

The flow model learns win chances by counting deals. Where large deals are slower or harder to win, the forecast in money comes out too high. The levelled model adds up every past forecast whose 60 days are over, compares the total with the revenue that followed, and scales later forecasts by the difference. If the gap was under 10%, it changes nothing.

## Results against the pass marks

| Check | Difference in error | 95% interval | Better in | |
|---|---:|---|---:|---|
| Flow model against the average | −5.9% | −7.3% to −4.5% | 75% of businesses | Pass |
| **Levelled flow model against the flow model** | **−20.1%** | −22.8% to −17.2% | 70% | Pass |
| **Levelled flow model against the levelled average** | **−2.7%** | −3.6% to −1.8% | 64% | Pass |
| Flow model in stable conditions, against the original win rates | −10.7% | −13.9% to −7.1% | | Pass |
| Levelled flow model in stable conditions, against the original win rates | −30.1% | −34.5% to −25.2% | | Pass |

The pass marks were an interval entirely below zero and a lower error in at least 60% of businesses. In stable conditions the mark was no more than 2% extra error.

Of the 200 businesses, 140 improved, 13 got worse, and 47 were left alone because their history was less than 10% off.

## Error for each method

| | Stable | Slowdown | Large deals slow | More losses | Stop | Average |
|---|---:|---:|---:|---:|---:|---:|
| Original win rates | 34.8% | 77.4% | 68.1% | 44.0% | 42.6% | 53.4% |
| Average of pace and recent chain | 31.5% | 46.4% | 51.2% | 37.2% | 36.4% | 40.5% |
| Flow model | 31.1% | 43.0% | 49.3% | 32.6% | 34.8% | 38.1% |
| Rescaled by results | 28.3% | 38.2% | 32.2% | 32.5% | 48.1% | 35.9% |
| Levelled average | 24.2% | 33.8% | 34.7% | 28.8% | 35.1% | 31.3% |
| **Levelled flow model** | 24.3% | 32.2% | 33.9% | 27.9% | 34.1% | **30.5%** |

How far the forecast ran too high or too low in total:

| | Stable | Slowdown | Large deals slow | More losses | Stop |
|---|---:|---:|---:|---:|---:|
| Flow model | +21% | +34% | +46% | +15% | +1% |
| Levelled flow model | +5% | +15% | +26% | 0% | −12% |

Five more methods are in [`summary.json`](../results/robustness/summary.json). None beat the levelled flow model on average.

## What to take from it

- **The correction did most of the work.** It cut the flow model's error by 20%. Choosing the flow model over a plain average, with both corrected, was worth 2.7%. In stable conditions the corrected average was very slightly better.
- **"Rescaled by results" was better when only large deals slowed**, at 32.2% against 33.9%. It was much worse in a sudden stop.
- **The correction can hurt.** In the stop, forecasts went from about right in total to 12% too low, and the 80% range held 71% of outcomes instead of 78%. [Recovery scenarios](recovery.md) are the answer to a stop, and they were not part of this test.
- **The range is still a little narrow.** In stable conditions the 80% range held 77% of outcomes.
- **Some businesses stay hard to forecast.** In stable conditions the error was 12% or less for the easiest tenth of businesses and 38% or more for the hardest tenth.

The plan said that if both bold checks and the stable check passed, the app would move to the levelled model in a separate change. It has. The demo's own forecasts did not change, because its history was less than 10% off.

## What this does not show

- These are simulated businesses, and the ranges they vary over are choices, not measurements. How often a real company would need the correction, or how much it would gain, is unknown.
- The simulator makes large deals slower in nearly every business. That is the fault the correction repairs, so the test suits it.
- The slowdown and more-losses conditions are separate random draws of each business, not the same deals with one thing changed. The other three share their deals up to the change.
- Practice on 40 other businesses shaped the method. Those results are kept apart, in [`practice.json`](../results/robustness/practice.json).

## Check it

All 60,000 forecasts are in `results/robustness/weekly.csv`. The errors, differences and shares in the first two tables were recomputed with separately written code and matched. Its intervals, drawn from different random numbers, were within 0.2 points.

```bash
python scripts/robustness_study.py evaluate --input results/robustness/weekly.csv
```

To simulate the businesses again, which takes about 20 minutes:

```bash
python scripts/robustness_study.py generate --set test --output build/robustness.csv
```
