# Independent Olist real-world validation — completed

**Study target:** recorded seller sign-up within 60 days of first contact. This is **not** Salesforce Closed-Won revenue. The underlying Olist leads are real anonymized observations, separate from the Revenue Intelligence Engine's synthetic forecasting experiments.

## Design and scope

- Source: [Marketing Funnel by Olist](https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist). User-supplied original two CSV files are used locally and are **not bundled** with this public-code checkpoint.
- Input records: **8,000** qualified leads and **842** recorded closed deals. **1** inconsistent win-before-contact record excluded.
- Chronological cohorts: January 2018 training (**1,141** leads), February 2018 calibration (**1,028** leads), May 2018 untouched test (**1,303** leads).
- Test observed recorded 60-day win fraction: **7.75%** (**101 / 1,303**).
- Label follow-up cutoff **2018-11-14** is an analyst-chosen proxy from the available file, **not independently verified as a complete outcome extract**.
- Only first-contact `origin` and weekday are candidate predictors. The won date is a target, never a feature. Seller segment and sales rep values only appearing in the closed-deal table are never used to score open leads.

## Results on real anonymized Olist records

| Method | Brier ↓ | Log loss ↓ | ROC-AUC ↑ | Mean predicted win rate |
|---|---:|---:|---:|---:|
| Overall historical rate | 0.07218 | 0.27658 | 0.500 | 10.34% |
| Lead-source historical rate | 0.07038 | 0.26418 | 0.645 | 9.84% |
| Raw logistic regression | 0.07074 | 0.26377 | 0.662 | 9.99% |
| Calibrated logistic regression | 0.07119 | 0.26820 | 0.662 | 11.21% |

The strongest **Brier point estimate** is the historical, lead-source-smoothed conversion baseline (**0.07038**), compared with **0.07218** for the overall historical rate. Their **paired, lead-bootstrap** Brier difference (source-specific minus overall) is **-0.00179**, with exploratory 95% CI **[-0.00287, -0.00072]** (3,000 resamples). This suggests source information improves the baseline in this selected real test cohort; it does **not** imply a general, stable gain over time.

The raw logistic has the best ROC-AUC point estimate, whereas sigmoid-calibrated logistic has **worse** Brier and log loss than raw logistic on May. The recalibrated model predicts a mean conversion rate of **11.21%** while the observed May fraction is **7.75%**. January/February/May recorded-win rates are **10.34% / 11.58% / 7.75%** respectively. Cohort drift is a plausible contributor to calibration degradation, **not a demonstrated causal explanation**.

![Brier comparison](olist_test_brier.png)

![Recorded-win cohort shift](olist_cohort_rate_shift.png)

![Lead-source conversion, test cohort](olist_source_conversion.png)

## What this does not establish

- No revenue amounts, full stage changes, dated seller activities, standard Closed Lost labels, or forecast category histories exist for the full lead universe. Thus this experiment cannot validate **AED 30/60/90-day Closed-Won revenue** forecasting.
- No recorded seller win within 60 days means **no matching recorded win** in this dataset extract, *not* a verified Lost outcome.
- Only one untouched test month was used; the original evaluation protocol was fixed before seeing May results. Test-period data have not been used to change model configurations. The displayed confidence intervals do not adjust for multiple exploratory comparisons. Different MQL records may refer to the same seller; this dataset does not provide seller IDs for all leads, so lead-level resampling may understate dependence.
- The real dataset has limited lead-time predictors, substantial historical shifts, and uncertain completeness of source follow-up. It is an independent feasibility/validation study, **not proof of performance in real production CRM systems**.

## Reproducibility

From project root after installing package dependencies, keep the user-owned Olist CSV files in `data/external/olist/` and run:

```bash
python -m revenue_engine.olist_validation \
  --mql data/external/olist/olist_marketing_qualified_leads_dataset.csv \
  --deals data/external/olist/olist_closed_deals_dataset.csv \
  --observation-end 2018-11-14 \
  --out results/real_validation --bootstrap 1000

python -m revenue_engine.olist_reporting \
  --mql data/external/olist/olist_marketing_qualified_leads_dataset.csv \
  --deals data/external/olist/olist_closed_deals_dataset.csv \
  --results results/real_validation
```

SHA256 source file fingerprints (for auditing exact inputs, without redistributing them):

```
olist_marketing_qualified_leads_dataset.csv  5537753b7549ce4068e52e2402c29f2773c5375fc0575520ae8f3f301f666573
olist_closed_deals_dataset.csv  1433f402d8fff00ca167579de641d9525f6e846368958c166f699ef1b0c31f3d
```
