# Early warning test: pass marks set in advance

This page was committed before the evaluation simulations were generated. The rule, settings and pass marks below are frozen. Results will be published whether they pass or fail.

## Questions

1. Can weekly deal progress show that a revenue forecast is going wrong before its 60-day results arrive?
2. Can the same signal correct the forecast?

## The rule

Each Friday, take the deals that were open the previous Friday. Count how many moved to a later stage or were won. Compare that with the number expected from each deal's stage and time in stage, adjusted for the usual rhythm of the quarter. All expectations come from the same business's history before monitoring begins.

- **Caution:** add the last 4 weekly shortfalls, standardised. Open a caution at 2.4 or above. Close it below 1.4.
- **Pace:** actual progress divided by expected progress over the last 8 weeks.
- **Pace-adjusted forecast:** the original 60-day forecast multiplied by pace, every week, whether or not a caution is open.

The code is in [`early_warning.py`](../src/revenue_engine/early_warning.py). The rule never sees the change date, future outcomes or hidden simulator variables.

## Simulated businesses

60 new businesses, seeds 82001 to 82060. Each has 2,000 opportunities over four years, about 150 open at a time. Every business is run under seven scenarios and monitored for 60 Fridays. The change date differs between businesses, from 9 January to 29 May 2026.

| Scenario | What changes | Effect on 60-day revenue in development runs |
|---|---|---:|
| Stable | Nothing | |
| Seasonal | Quarter-end rush and slower summers, no slowdown | +1% |
| Small | Conversion multiplier 0.95, cycle multiplier 1.05 | 0% |
| Medium | 0.90 and 1.10 | −12% |
| Large | 0.82 and 1.22 | −22% |
| Seasonal and medium | Both | −19% against seasonal |
| Discount | Deals move normally, but every later win closes 20% lower | Not run in development |

The discount scenario is a deliberate blind spot. Deal progress contains no information about it, so the method **should fail** there.

## Pass marks

| Check | Pass mark |
|---|---|
| False cautions, stable | At most 1 per business per year |
| False cautions, seasonal | At most 1 per business per year |
| Speed | At least 80% of large slowdowns flagged within 8 weeks |
| Meaning | Revenue lands below the 80% range at least 1.5 times as often under a caution as when clear, with a 95% interval above 1 |
| Correction | Pace adjustment cuts total absolute forecast error after a large slowdown by at least 20% |
| Do no harm | Pace adjustment raises error in stable businesses by no more than 5% |

"Meaning" pools weeks after the change date: half the weight on stable businesses, a quarter each on medium and large slowdowns. The ratio depends on that mix. Intervals resample whole businesses 2,000 times.

**If "Meaning" fails**, the flag will be described only as a slowdown in deal progress, not a forecast warning. **If "Correction" or "Do no harm" fails**, the adjusted forecast will not be offered as a feature.

Results for small, medium, seasonal and discount scenarios are reported without a pass mark.

## What was tried first

Development used 40 other businesses, seeds 71001 to 71040, and six scenarios. It compared windows of 4 to 13 weeks, several opening and closing levels, expectations with and without the quarterly adjustment, and a rule that watches only matured forecast errors. Pace windows of 4, 8 and 13 weeks were compared, always on or only during a caution. An earlier pilot compared CUSUM with a four-week rule and found no clear advantage, so the simpler rule was kept.

On the development runs the frozen rule met every mark above. That is expected, because it was chosen on them.

## Limits known before the test

- The same simulator supplies the development and evaluation businesses. Passing shows the method works on new businesses of this kind. It does not show that it works in a real one.
- In this simulator a slowdown reduces deal progress and revenue together. Pace adjustment depends on that link. The discount scenario shows what happens without it.
- Medium slowdowns were caught within 8 weeks in only 40% of development runs. With about 150 open deals, a modest slowdown is hard to separate from ordinary variation.
