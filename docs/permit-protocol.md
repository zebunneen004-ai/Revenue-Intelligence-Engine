# Real slowdown test: plan published in advance

This page was committed before any forecast was scored on permits after 2018. The result will be published whichever way it goes.

## Question

The flow model [won in simulation](method-contest.md), and its [loan test](real-data-test.md) was inconclusive because nothing there clearly slowed down. Does it help when a real process is hit by a real shock?

## Data

[San Francisco building permits](https://data.sf.gov/d/i98e-djp9): 215,496 records filed from 2016 to 2021. The building department [closed on 17 March 2020](https://sfdbi.org/department-building-inspection-closed-due-covid-19). This is not B2B sales. It is a real queue where each case has a value, waits, moves forward, and ends.

| Sales idea | In the permit data |
|---|---|
| Deal | Full-review permit: additions, new buildings, demolitions, excavation |
| Stages | Filed, then approved |
| Won | Issued |
| Lost | Withdrawn, cancelled, refused or expired before issue, or open for more than a year |
| Value | Estimated cost, capped at $1 million so one tower cannot decide the score |

Permits open more than a year are dropped because the file starts in 2016, so older ones are missing.

**Over-the-counter permits are reported but not judged.** They make up 92% of the file, but 98% of those issued by 2018 were approved and issued at the same moment, so they have no stages to move through.

## Test

The [seven contest methods](method-contest-protocol.md) run with their published settings. Forecasts cover 60 days.

| Period | Learned from | Scored |
|---|---|---|
| Shutdown | 2018 and 2019 | 41 Fridays, 20 March to 25 December 2020 |
| Steady | 2017 and 2018 | 52 Fridays, 4 January to 27 December 2019 |

Two parts of the method are switched off. The file has one cost per permit, so there are no closing prices to compare. There is also no quarter-end adjustment, because permits have no sales quarter.

## Pass marks

Error is total absolute error as a share of what was issued. It is measured twice: by value, and by number of permits.

| Check | Pass mark |
|---|---|
| Was there a slowdown? | Forward moves at 80% of normal or less, over the 8 Fridays from 27 March. If not, this is not a slowdown test |
| **Main: flow model against the original, shutdown** | At least 20% less error, with a 95% interval below zero. Both measures: supports. One: mixed. Neither: does not support |
| Flow model against the recent chain and refreshed rates, shutdown | Less error on both measures. The interval is reported, and a win without one is called unproven |
| Flow model against the original, 2019 | No more than 10% extra error on both measures |
| Early warning, shutdown | A caution opens by 15 May 2020 |
| Early warning, 2019 | No more than one caution opens |

Intervals resample blocks of 9 weeks. The caution rule is the [published one](early-warning-protocol.md), with weekly noise measured on the history period, as in the loan test.

## What this test can and cannot show

Shutdowns of known size were simulated 200 times each, from 2017 and 2018 permit rates.

| Simulated speed after the shock | Original error | Flow error | Main mark met | Ahead of recent chain | Ahead, with interval |
|---|---:|---:|---:|---:|---:|
| No slowdown | 11.0% | 12.4% | 4% | 38% | 5% |
| Steady at 80% | 30.7% | 15.3% | 80% | 66% | 20% |
| Steady at 60% | 80.3% | 23.1% | 100% | 98% | 44% |
| 25% for 8 weeks, then 75% | 49.8% | 20.3% | 86% | 80% | 24% |
| 25% for 6 weeks, then normal | 13.8% | 17.4% | 0% | 62% | 3% |

- **A lasting slowdown should be a clear win** over the original.
- **A quick recovery should be a loss.** The original would be right again before the flow model finished adjusting.
- **One shock can rarely prove a lead over the recent chain**, even where the lead is real.

## What the practice run showed

The code was checked on 2017 and 2018 only, with later dates hidden, scoring 43 Fridays in 2018.

| 2018, full review | Original | Rescaled | Refreshed | Chain | Recent chain | Pace | Flow |
|---|---:|---:|---:|---:|---:|---:|---:|
| By value | 15.3% | 23.1% | 15.3% | 14.6% | 14.2% | 14.8% | 11.8% |
| By number | 10.8% | 11.5% | 11.3% | 10.3% | 11.6% | 17.4% | 13.5% |

The flow model came first by value and sixth by number. That is why both measures must pass. It was 26% worse than the original by number, so **the 2019 check may well fail**.

## Known before the test

- The city and the shutdown date were chosen because offices were known to have closed.
- Before this plan, the only things seen beyond 2018 were the first few records, how complete each column is, and totals by status and permit type. Nothing was counted by date.
- The file shows permits as they stand today. If the city later corrected a cost or date, the original entry is gone.
- One city and one shock. This is a single case, whatever the result.
