# Phase 4 — Real-world marketing funnel validation (separate experiment)

**Status: reproducible ingestion/modelling code and tests complete; full real-data model run requires the two original Olist CSVs. No real-world prediction scores are claimed in this checkpoint.**

## Independent source and audit

Official dataset: **[Olist, Marketing Funnel by Olist](https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist)**. The dataset comes from an anonymized/sampled real seller-acquisition funnel, **not** the simulator and **not** an employer CRM. The Olist dataset was inspected through a public GitHub mirror of the files (used solely for schema/source sanity checks): https://github.com/luciocolombo/Marketing_funnel_analysis . Obtain your files from the **original Kaggle dataset** for reproduction. License terms shown on Olist-associated sources are CC BY-NC-SA 4.0; verify original package terms before sharing data, and **do not bundle the raw CSVs in a public repository**.

Source audit, independently checked (not model evaluation):

| Item | Observed |
|---|---|
| Marketing-qualified lead rows | 8,000 |
| Closed-deal rows | 842 |
| Lead keys | 8,000 distinct |
| Recorded win date range | 2017-12-05 through 2018-11-14 |
| Lead first-contact range | 2017-06-14 through 2018-05-31 |
| Recorded won event predating first contact | 1 source inconsistency, excluded by validation code |

Crucial caveat: the source does **not** have complete per-lead Closed Lost flags, deal amounts, stage histories, rep forecast categories, or reliable full observation-window metadata. It cannot directly test the main synthetic Closed-Won *revenue* estimand. The public data also show sharp cohort variation; a random split would conceal that.

## What is actually tested

**Different target:** recorded seller signup (`won_date`) within 60 days of `first_contact_date`, *not* a business contract revenue forecast. Non-recorded wins are marked `no recorded win within 60 days` for this data extract; they are **not** labeled Closed Lost or confirmed permanent nonconversions.

Historical cohorts: **Jan 2018 train, Feb 2018 calibration, May 2018 untouched test**. Under the assumed observation end of 2018-11-14, all May labels are more than 60 days old. The oldest Jan and Feb labels are also mature by May 1, when May scoring begins. March/April outcomes are intentionally **not used** for training or calibration of May leads. Only fields available at first contact are allowed in predictors: `origin` and weekday of contact. `landing_page_id` is available but withheld initially because it is high-cardinality, and deal-only attributes (`lead_type`, sales rep, segment, `won_date`) cannot be used as features for open leads.

Methods: historical Jan prevalence; Jan-origin smoothed 60-day rates; Jan-trained logistic model; sigmoid recalibration on Feb labels only. Untouched May evaluation with Brier, log loss, AP/AUC if both outcomes exist, and paired lead-bootstrap CIs vs prevalence. Never tune hyperparameters using May outcomes.

**Limitations:** a single test-month and incomplete outcome verification substantially limit external validity. These data are **not evidence of real enterprise CRM revenue forecast improvement**. The exact as-of observation cutoff is not provided by a separate extraction manifest; `2018-11-14` is a proxy based on latest recorded `won_date`, not independently confirmed complete follow-up.

## How to run with original data

Download `olist_marketing_qualified_leads_dataset.csv` and `olist_closed_deals_dataset.csv` to `data/external/olist/` (excluded from public source), install `python -m pip install -e '.[test]'`, then:

```bash
python -m revenue_engine.olist_validation \
  --mql data/external/olist/olist_marketing_qualified_leads_dataset.csv \
  --deals data/external/olist/olist_closed_deals_dataset.csv \
  --observation-end 2018-11-14 \
  --out results/real_validation
```

The runner creates `olist_test_predictions.csv`, `olist_test_metrics.csv`, and `olist_manifest.json`. Audit the output and outcome completeness before releasing an externally worded finding. Tests use **a separate synthetic fixture** only to verify that the code runs and enforces chronological constraints.
