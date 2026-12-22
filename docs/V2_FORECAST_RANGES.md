# How reliable was the 60-day forecast?

A director needs a range for planning and a way to challenge it. A wide range can contain most outcomes and still be too vague to use. This experiment measures both the width and the cost of missing the range.

**[Download the interactive replay](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/raw/refs/heads/v2-commercial-intelligence/examples/v2/forecast-ranges.html)** · [Source audit](../powerbi/data/WeeklyModelAudit.csv) · [Implementation](../src/revenue_engine/forecast_ranges.py) · [Independent checks](../tests/test_forecast_ranges.py)

![Synthetic forecast review with the range shaded in green, realized values and individual misses](../screenshots/v2-forecast-ranges.png)

**[When the range fails](V2_RANGE_STRESS.md)** · In a separate study of 20 new seed pairs, coverage fell from 83.5% to 63.8% under simulated slower selling conditions.

## Try it in a minute

1. Open the downloaded HTML and select **Next miss**. On 2 January 2026, the historical stage forecast was AED 21.08M. The 80% range ran from AED 17.89M to AED 24.27M. The simulated outcome came in about AED 518k below the lower bound.
2. Expand **Trace this range**. The newest forecast whose result could enter the calculation was issued on 31 October 2025. Its 60 days elapsed on 30 December. Eight more recent weekly outcomes were still unknown on 2 January.
3. Switch **Error history** to **First 12 weeks** and compare the coverage and width cards. Change **Target coverage** to **90%** to see the cost of wider protection.
4. Select **Stage rates + median correction** in the model table. The correction increased mean absolute error on these dates. Retain historical stage rates as the point benchmark and investigate the errors before adding complexity.

## Results on identical dates

The replay scores 40 Fridays from 26 December 2025 to 25 September 2026. These are simulated outcomes from the previously inspected V1 test archive. They are separate from the fictional two-Monday pipeline movement example and any personal Salesforce captures.

| Stage-rate range | Inside | Below | Above | Mean width | Mean interval score |
|---|---:|---:|---:|---:|---:|
| 80% expanding | 34/40 | 2 | 4 | AED 5.08M | AED 5.99M |
| 80% first 12 | 37/40 | 1 | 2 | AED 6.38M | AED 6.69M |
| 90% expanding | 39/40 | 0 | 1 | AED 6.99M | AED 7.19M |
| 90% first 12 | 40/40 | 0 | 0 | AED 8.50M | AED 8.50M |

At the 80% target, updating the range narrowed it by **20.5%** on average and reduced the interval score by **10.5%**. Three more outcomes fell outside the range. One additional outcome fell below the lower bound. If a downside miss is particularly costly, review these cases before setting a planning policy. The score weights both directions equally.

| Point forecast | Mean absolute error | Inside expanding 80% range |
|---|---:|---:|
| Historical stage rates | AED 1.62M | 34/40 |
| Rich CRM logistic | AED 1.91M | 28/40 |
| Simple logistic | AED 1.92M | 31/40 |
| Stage rates + median correction | AED 1.92M | 30/40 |
| Fixed stage weighting | AED 7.16M | 29/40 |
| Forecast category | AED 8.78M | 25/40 |
| Raw in-window pipeline | AED 30.98M | 28/40 |

V1 evaluated all 60 weekly dates. The replay reserves 20 early dates for the first 12 results to mature. The different date sets explain why point metrics differ from the V1 table. The underlying models were not retrained.

## Protocol

- The input is the [synthetic weekly audit](../powerbi/data/WeeklyModelAudit.csv) with six forecasts per Friday. For each date, all six entries must agree on realized value, pipeline, deal count and wins. The loader checks redundant errors within AED 0.00001 for floating-point noise. It then rounds actuals and forecasts independently to integer fils, half away from zero.
- At date t only outcomes from dates s with s + 60 days ≤ t are eligible. The new point challenger adds the median signed residual (actual minus original stage forecast) over eligible dates to today's stage forecast and clips at zero. Before any outcomes mature, it uses the unadjusted stage forecast. Each issued prediction is preserved. Its own subsequent errors set its ranges.
- For target c and n eligible errors, take the absolute error at one-based sorted rank ceil((n + 1)c). Add and subtract that radius from the point and truncate the lower endpoint at zero. Expanding uses the full eligible history. First 12 uses only the first 12 eligible errors for the radius. The selected history policy never changes the point.
- For bounds L and U and outcome y, the interval score is (U − L) + 2 × max(L − y, y − U, 0) / (1 − c). Lower is better at a common target. Coverage includes endpoints. The report rounds means to the nearest fil before formatting.
- The [rank rule](https://people.eecs.berkeley.edu/~angelopoulos/publications/downloads/gentle_intro_conformal_dfuq.pdf) is inspired by conformal prediction. Repeated deals, overlapping targets and an updating forecaster make a general exchangeability assumption unjustified here. Empirical coverage is descriptive. See [Hyndman and Athanasopoulos on interval scoring](https://otexts.com/fpptr/distaccuracy.html).
- Each sensitivity group uses every ninth evaluation Friday, 63 days apart. All nine possible starting offsets are reported. Within a group, target windows do not overlap, but deals and calibration history can recur. Each group has just four or five dates. The nine groups are not independent replications.

The archived test period informed the choice of benchmark. This is an exploratory replay with chronological safeguards. A deployment decision would require untouched periods, broader sales conditions, approved data definitions and an agreed cost for downside misses. No live forecast, calibrated probability of hitting quota or financial commitment is implied.

## Reproduce

Run from the V2 repository root with Python 3.11 or later. This command needs only the standard library and reads the tracked synthetic CSV. It makes no Salesforce, browser or model API requests.

```powershell
$env:PYTHONPATH = "src"
py -3 -m revenue_engine.forecast_ranges --output build/forecast-ranges-v1
Invoke-Item build/forecast-ranges-v1/forecast-ranges.html
py -3 -m unittest discover -s tests -p test_forecast_ranges.py
```

On macOS or Linux, use `PYTHONPATH=src python3 -m revenue_engine.forecast_ranges --output build/forecast-ranges-v1`. Use a fresh output directory each time.

The offline HTML includes all outcomes for inspection. The adjacent JSON records the input SHA-256, all issued points and outcome dates, 28 comparisons, 1,120 dated ranges and scores, and the non-overlapping slices. The hash identifies the exact input bytes and can vary with line endings. Tests separately reconstruct the ranges and scores, perturb unavailable outcomes and check that the downloadable report matches the generator.
