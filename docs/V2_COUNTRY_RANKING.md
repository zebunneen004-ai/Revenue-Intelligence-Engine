# Country ranking (first increment)

Rank all observed countries by a supported metric using the normal Ask box:
"Rank GCC countries by weighted pipeline", "Rank countries by lead conversion
rate", or append "lowest to highest". Supported metrics: open pipeline,
weighted pipeline, lead count, lead conversion and lead-to-opportunity rate.
The bounded interpreter does not invoke a model. A review step precedes
calculation. All captured dates only; additional filters, top-N, rankings by
other dimensions and alternative natural-language phrasing are not yet
supported. Unrecognized ranking requests decline instead of substituting a
single query.

Each group is calculated independently by the existing analyst, and evidence
IDs must be disjoint and cover the full metric population. Exact lead ratios
determine rate order, reported minor-unit values determine monetary order.
Competition ranks preserve exact ties and unavailable values are unranked.
No unobserved country is assumed zero. The table and chart preserve group
values and counts. No joins, forecasts or causal claims. Browser testing
and nonzero live portfolio benchmarks remain pending.

Live acceptance at f8e7028: all four rankings returned expected ordering
and the ambiguous lead month request declined. Reported aggregates reconcile:
USD 14,639,500 open, USD 6,889,375 weighted, 170 opportunities, 120 leads,
45 converted, 30 linked. Qatar and UAE share ascending rank four at 30%.
CI initially failed three decline tests because the opportunity test double
lacked unavailable(); 288 passed. Replace the incomplete fixture with a
real Analyst. Lead-only unsupported rankings now use lead source dates.
Add explicit scoped ranking requests for remaining month, next month,
next 90 days, overdue close dates and leads created this/last month.
Ambiguous lead conversion event periods remain unsupported. Country groups
remain the observed full-snapshot universe; a group without scoped open
opportunities has zero value; a lead rate without a denominator is unavailable.
Evidence coverage is verified against the same filtered full query.
Ascending summary says lowest rather than first place. Live scoped-ranking
validation and new CI verification are pending.

Live retest at deb9fea: all five dated rankings completed. Remaining-month
open pipeline USD 3,247,000 (33), next-90-day weighted pipeline USD
5,330,850 (123), overdue open USD 657,000 (10) reconcile to prior reports.
December lead cohort has all 120 captured leads; November has no captured
leads and all rates correctly unavailable. CI passed. These are aggregate
checks, not independent record-level recalculation.
