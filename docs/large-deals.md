# Watching large deals on their own

**When only the largest fifth of deals slowed to 60% of normal speed, the main caution flagged 36% of businesses within 8 weeks. With a second caution for large deals, 67% were flagged. The cost is about one more false caution every five or six years.**

All data is simulated. The [plan](large-deals-protocol.md) and the code were published in commit [`cf32e28`](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/commit/cf32e285ca48d3f82b08cf6c5074fa532c3dabf8) before the 200 test businesses were generated. Plan and results came from the same person within the hour.

## The idea

The [main caution](early-warning.md) counts deals. A fifth of the deals can hold most of the money, and if only those stall, the count barely moves. So the largest fifth now has its own caution, with its own normal and the same rule.

## Results against the pass marks

| Check | Pass mark | Result | 95% interval | |
|---|---:|---:|---:|---|
| Extra businesses flagged within 8 weeks | ≥ 20 points | **31 points** | 25 to 38 | Pass |
| False cautions a year, large deals | ≤ 0.5 | **0.25** | 0.18 to 0.32 | Pass |
| False cautions a year, both together | ≤ 1.2 | **0.84** | 0.70 to 0.98 | Pass |

## Share of businesses flagged

| | Main caution, 8 weeks | Either, 8 weeks | Main caution, 26 weeks | Either, 26 weeks |
|---|---:|---:|---:|---:|
| Large deals at 60% speed | 36% | **67%** | 73% | **90%** |
| Large deals at 30% speed | 67% | **96%** | 93% | **100%** |
| Nothing changed | 14% | 16% | 30% | 35% |

The last row matters. Some flags in the first two rows would have come anyway.

## What else it showed

**The main caution is false more often than first published.** With nothing wrong it opened 0.66 times a year across these differing businesses, against 0.40 when [every business was alike](early-warning.md). The app now quotes the higher figure.

## What this does not show

- One business in three was still not flagged within 8 weeks at 60% speed.
- A slowdown in just two or three deals is too small for any count. The [list of deals to check](app.md) is the place to catch those.
- The forecast itself is not corrected. The app says it may be too high.
- The watch is off when deals are nearly all one size, or when large deals make less than one move a week. That was 1% of these businesses.

## Reproduce

```bash
python scripts/large_deals_study.py evaluate --input results/large_deals/weekly.csv
```

To simulate everything again, which takes about six minutes on two processor cores, use a new output file:

```bash
python scripts/large_deals_study.py generate --set test --output build/large.csv
```
