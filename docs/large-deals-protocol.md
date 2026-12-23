# Watching large deals: plan and pass marks

This page was committed before the test businesses were generated. The rule, settings and pass marks are fixed. Results are published whether they pass or fail.

## The problem

The [caution](early-warning.md) counts deals. If only the largest deals slow down, most deals still move normally and the caution can stay quiet while most of the money stalls.

## The rule

Watch the largest deals on their own, by the rule already in use.

- **Large** means the top fifth of open deals by value, over the history before monitoring. The cut-off never changes afterwards.
- **Normal** is learned from those deals alone. Large deals that have always been slow do not raise a caution.
- **The caution** opens at 2.4 and closes below 1.4 over four weeks, as it does for all deals. Nothing was tuned.
- **No watch** when more than 30% of deal-weeks are at or above the cut-off, or when large deals make less than one move a week on average.

The first caution is not changed. The code is `largest` and `large_deals` in [`outlook.py`](../src/revenue_engine/outlook.py), and the study runs that code.

## The test

200 new businesses, seeds 151001 to 151200. They differ from one another in the six ways described in the [other plan](robustness-protocol.md#the-businesses). Each is watched for 60 weeks. In one version nothing changes. In the others the largest fifth of deals slow to 60% or 30% of normal speed, and all other deals carry on.

| Check | Pass mark |
|---|---|
| Businesses flagged within 8 weeks when large deals run at 60%, by either caution, against the first caution alone | At least 20 percentage points more, with a 95% interval above zero |
| False cautions from the new watch when nothing changes | At most 0.5 a year |
| False cautions from both together | At most 1.2 a year |

Intervals resample whole businesses 5,000 times.

**If the first check fails**, the new watch is not added. **If either of the others fails**, it is shown as a figure and raises no caution.

## Known before the test

The same code was run on 120 other businesses, seeds 148001 to 148120. The first caution flagged 41% within 8 weeks and both together 72%. The new watch gave 0.26 false cautions a year and both together 0.94. An earlier trial on the same businesses also tried opening levels of 2.8 and 3.0 and windows of 8 and 13 weeks. They were not clearly better, so the existing rule was kept.

**The first caution was false more often here than published.** It opened 0.78 times a year with nothing wrong, against 0.4 when all businesses were alike. The test measures that again.

A second watch adds false cautions. That is its cost, and the pass marks limit it.

## Run it

```bash
python scripts/large_deals_study.py generate --set test --output results/large_deals/weekly.csv
python scripts/large_deals_study.py evaluate --input results/large_deals/weekly.csv --output results/large_deals/summary.json
```
