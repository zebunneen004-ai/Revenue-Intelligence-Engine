# Is your team big enough for the alarm?

**It depends on how many deals normally move forward each week. With 20, the caution catches a drop to 60% of normal speed almost every time within 8 weeks, and a drop to 80% about two times in three. If weekly activity is lumpy, you need four times as many deals for the same result.**

## A rule you can work out by hand

The [caution](early-warning.md) opens when four weeks of shortfall add up to 2.4 standard deviations. If *E* deals are expected to move each week, each with chance *p*, the average shortfall reaches that level when speed falls to

```math
1 - 1.2 \, s \, \sqrt{\frac{1 - p}{E}}
```

Here *s* is how lumpy weekly activity is: 1 for deals that move independently, higher when work comes in batches. So **a slowdown half as deep needs four times the deals**. Doubling the lumpiness costs the same.

[`revenue-outlook`](outlook.md) works this out from your own history and prints it in the report.

## How often a slowdown is caught within 8 weeks

Simulated weeks, 20,000 runs per cell, with *p* = 13%.

**Independent deals, *s* = 1**

| Moves expected per week | Drop to 80% | Drop to 60% | Drop to 40% | Drop to 20% | False cautions per year |
|---:|---:|---:|---:|---:|---:|
| 5 | 15% | 57% | 96% | 100% | 0.14 |
| 10 | 33% | 92% | 100% | 100% | 0.17 |
| 20 | 68% | 100% | 100% | 100% | 0.27 |
| 40 | 92% | 100% | 100% | 100% | 0.24 |
| 80 | 100% | 100% | 100% | 100% | 0.25 |
| 160 | 100% | 100% | 100% | 100% | 0.27 |

**Lumpy weeks, *s* = 2**

| Moves expected per week | Drop to 80% | Drop to 60% | Drop to 40% | Drop to 20% | False cautions per year |
|---:|---:|---:|---:|---:|---:|
| 5 | 0% | 0% | 0% | 0% | 0.00 |
| 10 | 3% | 12% | 53% | 99% | 0.04 |
| 20 | 12% | 58% | 99% | 100% | 0.12 |
| 40 | 31% | 95% | 100% | 100% | 0.15 |
| 80 | 63% | 100% | 100% | 100% | 0.19 |
| 160 | 93% | 100% | 100% | 100% | 0.21 |

San Francisco's permits had a lumpiness of 2.0 to 2.4. The simulated businesses were close to 1. Expect a real sales team to be somewhere between, and check the report.

## What to do if you are too small

- Merge regions or products that would slow down together.
- Treat a quiet caution as "not enough evidence", never as "all clear".
- With fewer than about 10 moves a week, talk to the reps. It will be faster.

## Limits

The speed is assumed to drop once and stay down. A closure shorter than four weeks can be over before the caution opens. The share caught also assumes that normal speed is known exactly, which flatters it slightly.

```bash
python scripts/detection_limits.py
```
