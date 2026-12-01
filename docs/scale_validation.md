# 60-day Scale Validation — Revenue Intelligence Engine

**All numerical findings are on synthetic data.** This is a scaling and single-seed check, **not** the final multi-seed study, external validation, or a demonstrated real-world revenue improvement.

## Execution and quality

- The 10,000-opportunity pipeline completed in **28.47 seconds**, peak memory **573,772 KB**.
- The 20,000-opportunity pipeline completed in **59.09 seconds**, peak memory **983,172 KB**.
- The corrected 2,000-opportunity comparator completed in **7.29 seconds**, peak memory **251,980 KB**.
- All three experiments used simulator seed **2027** and a stable-regime configuration. They are **not independent random seeds or nested samples**: changing the total opportunity count changes the random draws, so the resulting universes differ.
- Both 10k and 20k runs have **60 weekly untouched-test snapshot dates** with full 60-day outcome maturity.
- The 20k run produced **219,879 historical snapshot rows** across all eras, including **89,939 test rows**.
- Corrected same-stage repeats no longer reset stage age or inflate actual stage-change counts.
- **10 automated unit/data-leakage tests pass**; 20k full-table QA reports no referential/timestamp errors; all opportunities in the 20k snapshot panel have unique (opportunity_id, snapshot_date) pairs.
- No LexisNexis or other employer data was used.

## Revenue error by scale

Relative MAE = average absolute aggregate weekly forecast error divided by average realized 60-day won revenue. Absolute AED MAE naturally scales with total opportunity count and should not be compared across sizes without normalization.

| Approach | Corrected 2k | 10k | 20k |
|:--|--:|--:|--:|
| Historical horizon-stage rates | 17.65% | 5.71% | 7.27% |
| Stage + age logistic | 18.79% | 12.77% | 7.77% |
| Richer CRM logistic | 23.50% | 12.29% | 7.77% |
| Fixed stage weights | 28.80% | 30.35% | 29.70% |
| Rep forecast category | 33.26% | 35.92% | 36.74% |
| Raw in-window pipeline | 152.64% | 139.15% | 138.17% |


### 20k headline numbers

- Best point-estimate 60-day aggregate revenue MAE: **AED 1,612,130**, historical horizon-specific stage rates.
- Simple stage + stage-age logistic: **AED 1,723,150**.
- Rich CRM logistic: **AED 1,722,285**.
- Paired opportunity-cluster bootstrap 95% interval for **candidate MAE minus stage-rate MAE**: **AED -384,613 to AED 613,600**. It includes zero: this *one experiment* does not establish which of these two approaches has lower expected revenue MAE.
- Rich CRM logistic versus simple logistic MAE difference is negligible at 20k; no meaningful revenue superiority is claimed.

## Probability scores are not revenue forecasts

- 10k paired deal-bootstrap 95% CI for **rich Brier minus simple Brier**: **[-0.00369, -0.00171]**.
- 20k paired deal-bootstrap 95% CI: **[-0.00260, -0.00103]**.
- The intervals exclude zero in the favorable direction for richer probabilities on these synthetic runs. This does **not** imply better revenue MAE, because probability scores and aggregate amount-weighted errors answer different questions.
- At 20k, the rich model has negative forecast bias of approximately **AED 1,056,992 per snapshot** (underforecasting). The stage-rate baseline's mean bias is close to zero in this run, but that does not prove it will stay unbiased across seeds or regimes.

## Important limitations

1. **Only one seed per size**. Repeated 20+ seeds are needed before discussing model performance trends, stability or generalization across simulated worlds.
2. The opportunity-clustered bootstrap respects repeated observations from each deal, but not all shared calendar-time dependence. A time-block or two-way clustered sensitivity remains to be implemented.
3. The runs use **frozen** fitted models and fixed calibration, not the expanding-window update policy. A fair expanding-window comparison is available for the earlier MVP and remains to be repeated at scale.
4. Feature definitions were corrected before the scale experiments: earlier 2k results from the original checkpoint are **not directly comparable** with the new results; the table uses a newly generated corrected 2k comparator.
5. Simulator distributions are deliberately simplified. There is no causal inference and no transfer claim to real companies.
6. Historical stage-rate forecasts are especially strong in this synthetic stable-regime setting. This is not a rule that holds for every real CRM.

## Next locked phase

1. Recheck fairness under equally refreshed expanding-window methods at scale, without using future outcomes.
2. Build a large-data **observable-feature** benchmark using only CRM-visible variables.
3. Build the conditional **full-state** oracle using hidden simulator state. A gap to the full-state oracle may reflect information unavailable to any CRM model.
4. Evaluate uncertainty across **20+ independent seeds** and multiple regime designs.
5. Add a separate real-world lead-conversion validation when data access and label maturity support it.

See `results/scale_comparison_60d.csv` and the per-scale tables under `results/comparisons/`.
