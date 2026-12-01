# Separate Olist real-data validation page

These **aggregated** tables describe the real Olist 60-day *recorded lead conversion* study. The Olist input files are licensed **CC BY-NC-SA 4.0** (https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist); attribute Olist and use the derived outputs accordingly.

Import `OlistModelMetrics.csv`, `OlistCohortRates.csv`, `OlistLeadSourceSummary.csv` as **three disconnected tables**. Do **not** relate any to synthetic AED-revenue forecast tables.

Recommended visuals:

- Horizontal bars: OlistModelMetrics[model] vs OlistModelMetrics[brier] (lower is better)
- Line/column: OlistCohortRates[cohort] vs OlistCohortRates[recorded_60d_rate]
- Lead sources: OlistLeadSourceSummary[origin], leads and observed_rate; filter leads >= 50 for interpretation
- Prominent footnote: *Real anonymized Olist data; recorded seller wins within 60 days, not Closed-Won revenue; missing win not confirmed Lost; May 2018 only test cohort.*

Do not reuse synthetic 60-day AED metrics or models on this page. The final `.pbix` must still be assembled in Power BI Desktop and audited against the result CSV files.
