# What happened on real data

**On 27 weeks of real loan applications, the simple stage-rate forecast was off by 5.1% on average. Adjusting it for pace changed little, and the evidence cannot say whether it helped.**

The data is [BPI Challenge 2017](https://data.4tu.nl/articles/_/12696884/1), 31,509 applications to a Dutch lender. The [plan](real-data-protocol.md) was published in commit [`a1f3580`](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/commit/a1f3580c953690c912677f0b7f42df977eaeda98) before the second half of 2016 was scored.

## Results

| 30-day forecast, 1 July to 30 December 2016 | Average error | Bias |
|---|---:|---:|
| Original, using historical stage rates | 5.1% | −2.6% |
| Pace-adjusted | 4.7% | −1.9% |
| Adjusted only during a caution | 5.1% | −2.6% |
| Rescaled by past results | 5.3% | +0.5% |

Pace adjustment cut total error by 6.0%. The plan set 5% as the mark for "supports the method", so by the letter of the rule it passed.

**We do not claim it as a success.** The 95% interval runs from −17% to +16%, which includes making things worse. The plan should have required the interval to exclude zero. The breakdown by loan purpose does not help the case either:

| Loan purpose | Original error | Pace-adjusted error | Change in total error | Verdict under the rule |
|---|---:|---:|---:|---|
| Car | 8.0% | 8.8% | +9% | Hurts |
| Home improvement | 5.3% | 5.3% | +1% | No material difference |
| Existing loan takeover | 7.3% | 7.1% | −2% | No material difference |
| Other, see explanation | 6.9% | 7.2% | +5% | No material difference |

## What we learned

- **Simple stage rates worked well on a real process.** Win rates learned from February to May predicted July to December within about 5%, with no retraining.
- **The caution stayed quiet.** It never opened for the lender as a whole in 27 weeks. It opened once, for one week, for car loans. The log does not say whether any slowdown happened, so this shows a low alarm rate and nothing about detection.
- **The method's main benefit is still untested on real data.** In simulation, pace adjustment helped when sales slowed sharply. This lender's average pace was 1.01, so there was no sharp slowdown to correct.

## What this does not show

- Loan applications are not B2B sales. Volumes are far higher, and every case follows the same process.
- It is one company and one half-year. The loan purposes share both, so they are not independent tests.
- The forecast covers 30 days here and 60 in the simulated study.

The methods were later tested on [a real shutdown](permit-test.md). A sales team's history with a known slowdown in it is still needed.

## Reproduce

The original log is not redistributed here. The [weekly totals](../results/real_process/weekly.csv) are enough to recalculate every figure above:

```bash
PYTHONPATH=src python scripts/real_process_test.py --weekly results/real_process/weekly.csv
```

To start from the log, download it from the link above and use `--log` instead.
