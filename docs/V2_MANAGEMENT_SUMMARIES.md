# Management-ready comparison explanations

The comparison engine now describes the already-computed result in plain language.
It uses the original group values, rate numerators and denominators, and signed
baseline differences. Money, counts, and percentage points remain distinct.
Ties and unavailable denominators are handled separately; no causal explanations,
recommendations, forecasts or extra model calls are inferred.

Percentage-point differences currently use the displayed rates rounded to two
decimal places, consistent with the existing calculation contract. A 2/3 vs 1/3
comparison therefore displays 33.34 pp rather than the difference of the exact
fractions rounded afterward. The synthetic data disclaimer stays visible;
full comparison limitations are expandable. Single-query limitations are unchanged.
The review wording applies to both AI and deterministic scope suggestions.

The result table, evidence, raw metrics, source, and snapshot date remain available.
Live validation of the updated presentation is pending. This is a presentation
increment, not a new calculation method or production deployment.
