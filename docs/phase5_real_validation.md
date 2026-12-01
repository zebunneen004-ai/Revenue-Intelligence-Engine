# Phase 5 — real-world Olist recorded-win evaluation

**Completed 21 November 2026.** The original user-supplied `archive (1).zip` contains `olist_marketing_qualified_leads_dataset.csv` and `olist_closed_deals_dataset.csv`. Both were ingested locally, parsed and evaluated by the independently developed Olist pipeline. The source data are real, anonymized and sampled observations from Olist, released under **CC BY-NC-SA 4.0**; please comply with attribution, noncommercial use and share-alike terms when distributing derivative materials. Original dataset: https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist

The experiment is **recorded 60-day seller-lead conversion**. It is **not** 30/60/90-day B2B contract revenue forecasting. Keep all real findings separate from synthetic Revenue Intelligence Engine monetary forecasts.

## Verified data audit

- 8,000 marketing-qualified leads, all distinct `mql_id` keys; 842 recorded closed-deal rows.
- One source anomaly where `won_date` precedes `first_contact_date` (excluded; March 2018 lead).
- Observation cutoff proxy: `2018-11-14`, the latest recorded win in supplied file; source extract completeness is **not independently certified**.
- Fixed chronological study: January 2018 train (1,141 / 118 recorded wins), February calibration (1,028 / 119), May untouched test (1,303 / 101).
- Only first-contact lead source (`origin`) and weekday are used as candidate predictors; none of the closed-deal-only seller/lead attributes are supplied as predictive features.
- Original CSVs and raw real lead IDs are excluded from the GitHub-ready release; full private checkpoint may include derived individual predictions for personal inspection.

## Findings

The historical **lead-source-smoothed** baseline achieves the lowest May-test Brier score (0.07038). Overall historical prevalence has 0.07218, raw logistic 0.07074, and sigmoid-calibrated logistic 0.07119. The source-smoothed minus overall Brier difference is -0.00179, paired-bootstrap 95% CI approximately [-0.00287, -0.00072] from 3,000 resamples. The raw logistic has the highest tested ROC-AUC (0.662), but no statistically established Brier advantage over the source baseline; the calibrated logistic has worse May Brier/log loss than uncalibrated logistic. **These comparisons describe this one held-out month only.**

May actual recorded-win rate is 7.75%; the Feb-calibrated model's mean predicted rate is 11.21%, consistent with temporal shift. Cohort rates were 10.34% (Jan), 11.58% (Feb), 7.75% (May). Do not assert that this drift is the proved cause of miscalibration.

Files: `results/real_validation/olist_real_data_findings.md`, `olist_test_metrics.csv`, `olist_cohort_rates.csv`, `olist_lead_source_summary.csv`, `olist_pairwise_brier_ci.csv`, `.png` plots and `olist_reporting_manifest.json` with input SHA256 fingerprints.

## Claims that are out of scope

- No recorded win != Closed Lost; no confirmed complete negative outcomes.
- No company revenue/amounts or full Salesforce stage history; this real study **cannot** validate a currency-revenue forecast.
- One held-out month + finite lead predictors + unknown extraction completeness make broad external claims inappropriate.
- MQLs can originate more than once per seller. With no seller ID for all leads, lead-level bootstrap may underestimate dependence; interpret CI cautiously.
- The real dataset is a separate study, not a substitute for controlled synthetic multi-seed forecasting work.

## Reproduction

See Phase 5 reproduction section in `README.md`. Original raw Olist CSVs must be downloaded separately and remain under `data/external/olist/`. `python -m revenue_engine.olist_reporting` generates the publication-safe aggregated tables, plots and analysis brief.
