# Phase 2 — Update-policy fairness, information benchmarks, and seed replication

**All numerical results in this document are on synthetic data.** No employer data or real-company sales outcomes are used. This is an intermediate experimental checkpoint, not a demonstrated production advantage.

## A. Same 20,000-opportunity universe: frozen vs expanding

The frozen results come from the original 20,000-opportunity pipeline with 60 fully observed weekly final-test snapshots and a 60-day Closed-Won revenue target. The expanding experiment re-fits the horizon-stage baseline, stage+age logistic and rich logistic models at each forecast date, using only historical snapshot outcomes whose full 60-day window had matured by that date. The most recent 13 mature weekly snapshot dates are reserved for calibration at each refit; logistic hyperparameters are held fixed. The fixed sales-stage and forecast-category policies do not update.

| Method | Frozen AED MAE | Expanding AED MAE | Expanding bias (AED) |
|---|---:|---:|---:|
| Historical horizon-stage rate | 1,612,130 | 1,685,321 | -600,002 |
| Stage + age calibrated logistic | 1,723,150 | 1,894,210 | -1,243,390 |
| Rich calibrated CRM logistic | 1,722,285 | 1,776,813 | -1,057,315 |

In this one stable-regime synthetic universe, retraining **does not improve aggregate revenue MAE**. It may improve under other simulation seeds or genuine drift; this table does not establish a general anti-retraining rule.

### Overlapping weeks and repeated deals

The expanding comparison includes 300 paired **opportunity-cluster** bootstrap replicates and 1,000 paired **moving-block calendar** bootstrap replicates with nine-week blocks, approximately the 60-day forecast horizon. These are separate dependence sensitivities, **not a combined two-way bootstrap**.

For rich logistic MAE minus horizon-stage MAE, the point estimate is +AED 91,491:

| Paired bootstrap | 95% interval (AED) |
|---|---|
| Opportunity-cluster | -347,426 to +403,375 |
| Nine-week time-block | -276,662 to +454,472 |

Both intervals cross zero. A reliable superiority claim is not supported.

### Fitting-era fairness sensitivity

The historical frozen stage-rate baseline in the original 20k implementation was fitted on **training-era rows only**; the final logistic models were fitted on **training + validation**. This makes the amount of available fit data unequal, though the stage-rate baseline was not given more data. We therefore independently recomputed the stage rate on training + validation without touching the final test labels:

- Training-only stage-rate MAE: **AED 1,612,130**.
- Training + validation stage-rate MAE: **AED 1,617,843**.

The small change does not reverse the reported ranking, but both versions are preserved for audit. For future new experiments, use the same fitting-era policy across fitted methods.

## B. 40,000 independent synthetic donor opportunities

To study whether more observable information or privileged simulator information can improve results, we generated **20 independent donor universes of 2,000 opportunities each** (seeds 31001–31020). The test universe is still the separate 20,000-opportunity seed-2027 run. Donors yielded 219,319 training/validation snapshot rows and 42,587 held-out donor-calibration rows. The benchmark model is a fixed-configuration histogram gradient booster; it uses *independently generated* training data and chronological calibration.

The two branches use the same donor data, model family, calendar dates and test deals:

1. **Large-sample observable benchmark:** CRM-visible stage, stage age, amounts, activities, forecast category, industry, rep team, revisions, etc. only.
2. **Hidden-information-enriched proxy:** those same observable features **plus six hidden static simulator variables**, such as account intent, latent budget and rep skill.

| Frozen-test approach | Revenue MAE (AED) | Brier |
|---|---:|---:|
| Original historical horizon-stage rate | **1,612,130** | Not recorded |
| Original rich logistic | 1,722,285 | Refer to original probability file |
| Observable donor-trained booster | 2,497,629 | 0.09357 |
| Hidden-enriched donor-trained booster | 2,248,204 | **0.08464** |

The hidden-enriched proxy improves *Brier score* relative to the observable booster, but both underforecast aggregate revenue and have higher revenue MAE than the original stage-rate baseline. The donor-trained models also differ from the original logistic in algorithm and training design, so these results **do not isolate the effect of training sample size alone**.

**Neither fitted booster is a true information ceiling or a mathematical oracle.** The privileged proxy does not have all dynamic generator state and can still be underfit or miscalibrated. The actual full-state conditional oracle requires a faithful simulator checkpoint-and-continue facility; see `docs/true_oracle_design.md`.

## C. 20 independent seed replications — development scale

A separate replication uses **20 seeds, 42001–42020, at 2,000 opportunities per seed**. The regularization values were held fixed from the 20k checkpoint. The same frozen design was applied within each seed without using the test era for tuning.

| Comparison (MAE first minus second) | Median AED difference | Runs first was better |
|---|---:|---:|
| Rich minus stage-rate | -252 | 10/20 |
| Rich minus stage+age logistic | +8,532 | 8/20 |
| Simple minus stage-rate | -6,559 | 12/20 |

The rich model had better deal-level Brier than the simple logistic in **10/20** seeds. These small synthetic runs indicate that the apparent model ranking changes across independent universes. They **do not constitute 20 independent full-scale 20k replications**.

## What can be concluded now

- The pipeline scales to 20k deals and can produce frozen or expanding forecasts from historical matured data.
- In one 20k stable-regime universe, expanding-window retraining worsened revenue MAE for the three statistical methods.
- The rich logistic had no statistically secure expanding-window revenue-MAE advantage over either stage rates or the simple logistic under the two performed bootstrap sensitivities.
- Hidden-state access improved the donor-trained booster's probability score; **it did not automatically improve revenue MAE enough to win**.
- At 2k opportunities over 20 independent seeds, the model ranking was inconsistent.

## Still required before a final portfolio claim

1. **Exact conditional full-state oracle** (or explicitly withdraw the “oracle” claim); preserve the important distinction between a fitted privileged proxy and the DGP expectation.
2. **20+ independent replications at 10k–20k scale** if making full-scale repeatability claims; the existing 2k seed sweep is only preliminary.
3. Recheck calibration, deal-size weighting, and aggregate forecast bias for large-sample benchmarks. Improving deal-level Brier score is not automatically improving revenue MAE.
4. Independent real-world study with dated, mature outcomes (if the dataset genuinely supports it) and executive BI layer.
5. Avoid production-ready claims until storage, authentication, refresh, data lineage, monitoring, error handling, and deployment are tested.

## Reproduce the current phase

From repository root in an environment with declared dependencies:

```bash
python -m pip install -e '.[test]'
python run_update_policy.py
python -m revenue_engine.update_uncertainty --root .
python -m revenue_engine.frozen_stage_sensitivity --root .
python -m revenue_engine.benchmarks --root . --donor-seeds 20 --donor-opportunities 2000 --max-iter 200 --bootstrap 300
python -m revenue_engine.seed_sweep --root . --seeds 20 --opportunities 2000
pytest -q
```

The benchmark and seed-sweep commands regenerate independent synthetic universes and require more computation than the unit tests. Precomputed artifacts are retained under `results/benchmarks/`, `results/update_uncertainty/`, `results/frozen_stage_sensitivity/` and `results/seed_sweep/`. The source code does not take hidden-state columns into the normal CRM or candidate-model feature tables.
