# Real data test: plan published in advance

This page was committed before any forecast was scored on the second half of the data. The result will be published whichever way it goes.

## Question

The [early warning test](early-warning.md) used simulated businesses. Does scaling a forecast by recent deal pace also help on a real process?

## Data

[BPI Challenge 2017](https://data.4tu.nl/articles/_/12696884/1): 31,509 loan applications to a Dutch lender, filed in 2016 and followed until 1 February 2017. It is not B2B sales. It is a real staged process in which each case moves forward, stalls, is won or is lost, and carries a money value.

| Sales idea | In the loan log |
|---|---|
| Deal | Application |
| Stages | Intake, offer made, waiting for documents, checking documents |
| Won | `A_Pending`, when an offer is accepted and approved |
| Lost | `A_Denied` or `A_Cancelled` |
| Value while open | Latest offer, or the amount requested before any offer |
| Value when won | The accepted offer |

## Method

The formulas and settings are those frozen for the simulated test: a 4-week caution window with levels 2.4 and 1.4, and an 8-week pace window. Three changes were unavoidable and are fixed here.

1. **The forecast covers 30 days, not 60.** The log lasts 13 months and a typical win takes two weeks.
2. **There is no quarter-end adjustment.** Five months of history cannot show a quarterly rhythm.
3. **Weekly shortfalls are divided by their own spread in the history period.** Work here moves in batches, so weekly counts vary more than independent deals would.

Win rates and expected progress use Fridays from 5 February 2016, before monitoring starts. Monitoring covers 27 Fridays, 1 July to 30 December 2016.

## Verdict rule

The measure is total absolute forecast error over the 27 weeks, for all applications together.

| Pace adjustment changes total error by | Verdict |
|---|---|
| A cut of 5% or more | Supports the method |
| Between −5% and +5% | No material difference |
| A rise of more than 5% | Hurts |

A 95% interval resamples 5-week blocks. The four largest named loan purposes are scored the same way as secondary results. They share one company and calendar, so they are not independent tests.

Two comparisons are reported without a verdict: adjusting only while a caution is open, and rescaling by the last 8 completed results.

The 80% ranges are not tested. Too few 30-day results mature within the period.

## What the practice run showed

The code was checked on events before 1 July only, scoring six Fridays in April and May. The original forecast was already very accurate, with an error of 3.4%. Pace adjustment raised it to 6.1%, which would count as **hurts**. The published method has not been changed in response. The caution-only comparison was added because of it.

One reason to expect trouble: this lender has about 1,500 open applications and steady results. Pace adjustment was designed for slowdowns, and in a stable process it can only add noise.

## Limits known before the test

- One company and one half-year. This is a single case, whatever the result.
- Nobody recorded whether a slowdown took place, so detection cannot be scored.
- Loan processing is not B2B selling.
