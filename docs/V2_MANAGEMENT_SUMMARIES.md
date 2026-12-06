# Management-ready comparison explanations

The comparison engine now describes the already-computed result in plain language.
It uses the original group values, rate numerators and denominators, and signed
baseline differences. Money, counts, and percentage points remain distinct.
Ties and unavailable denominators are handled separately; no causal explanations,
recommendations, forecasts or extra model calls are inferred.

Percentage-point differences now use exact rational rates from integer counts
and round the difference once, half away from zero, to two decimal places.
A 2/3 vs 1/3 comparison therefore displays 33.33 pp. The group rates are rounded
independently, so subtracting the two visible rates may differ by 0.01 pp.
The difference_raw field remains a decimal string representing the reported
difference; difference_exact_zero distinguishes exact ties from differences
that round to zero. Weighted pipeline unavailable due to incomplete CRM
probabilities is described separately from an empty lead denominator. The synthetic data disclaimer stays visible;
full comparison limitations are expandable. Single-query limitations are unchanged.
The review wording applies to both AI and deterministic scope suggestions.

The result table, evidence, raw metrics, source, and snapshot date remain available.
Operator reported successful live lead conversion and open pipeline comparisons
on 2026-12-06 at commit e5a7475. Saudi Arabia/UAE conversion was 60%/45% and
open pipeline USD 3,404,500/USD 1,402,000, a difference of USD 2,002,500.
At commit f658904, the operator reported lead-to-opportunity 40%/30% and
weighted pipeline USD 1,520,350/USD 716,525 (difference USD 803,825).
Reported arithmetic reconciles; underlying weighted rows were not independently
re-summed in this retest. The precision and unavailable-value regression
suite passed CI. No new forecasting capability or production deployment is implied.
