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
