# Commercial analyst interface — first redesign increment

Independent charcoal, red and white palette based on the previously documented
design direction; no corporate logos or affiliation claims. Full-snapshot KPI
cards are calculated using existing deterministic query functions at page load.
Opportunity and Lead cards retain independent capture dates, no combined
totals. Full-snapshot cards do not change with query filters or populate
conversation context. No new CRM calls, model calls, or data writes.

Comparison charts use the already-calculated raw values with zero baselines.
Rate charts use 0–100%; count and currency charts scale to the largest shown
value. Missing values have no bar, not a zero bar. Negative or invalid values
suppress the visual, not the exact result table. Chart widths use floating
point for display only; table and narrative retain exact reported values.

Desktop layout separates query tools and results; narrower layouts stack.
Review safeguards, result scope, evidence, source dates and methodology remain.
This is the first analyst design increment, not the final dashboard or
a usability-tested release. Browser screenshots, keyboard and narrow-screen
checks, downloads and independent end-to-end validation remain pending.
