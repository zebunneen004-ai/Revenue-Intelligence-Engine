# Revenue Intelligence Engine

## Latest checkpoint — Phase 6 (offline BI dashboard preview and audited Desktop build pack)

The synthetic forecast and real Olist aggregates now feed a separate, offline **interactive dashboard QA preview**. This is not a `.pbix` or a live Power BI report. The native Desktop build instructions, theme, and DAX are in `powerbi/PHASE6_DESKTOP_BUILD.md`. The newer Phase 6 work supersedes older phase-status notes below.

## Previous checkpoint — Phase 5 (independent real-data evaluation complete)

**Synthetic core:** The main system forecasts 60-day Closed-Won revenue in AED using simulated Salesforce-style data; Phase 3 includes 20 independent 10k-opportunity universes, chronology-aware training, fairness comparisons, uncertainty and conditional simulator benchmarking. **These revenue results are on synthetic data only.**

**Real independent study:** The user-supplied original **Olist Marketing Funnel** CSVs were evaluated for **recorded lead conversion within 60 days**, a different target from B2B opportunity revenue. The chronological design trained on January 2018 (1,141 leads), calibrated on February (1,028), and held out May (1,303). The historical lead-source model achieved the lowest Brier score, **0.07038**, vs **0.07218** for the overall-rate baseline. The raw logistic scored **0.07074** and sigmoid-calibrated logistic **0.07119**. The paired bootstrap interval for source-specific minus overall Brier excludes zero in this single test cohort; results may not generalize. A source win absence is **not** a confirmed Lost outcome.

**Read the real-data findings and visualizations:** [`results/real_validation/olist_real_data_findings.md`](../results/real_validation/olist_real_data_findings.md). The source-data provenance is recorded by SHA256; **original Olist CSV files are intentionally not bundled**. [Original licensed source](https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist) (CC BY-NC-SA 4.0). The source package omits individual-level real-data predictions as well.

**Power BI:** The synthetic 60-day fact/dimension exports, DAX measures, model setup guide and Phase 6 offline interactive preview are ready. The final `.pbix` is **not yet assembled**. Independent Olist aggregate tables and real-model metrics are provided under `powerbi/olist/` for a clearly separate real-data tab; they are not mixed with synthetic AED revenue.

**Tests:** 30 tests pass in the Phase 5 checkpoint, including real-study reporting tests using synthetic fixtures. The real predictive results above were run against the supplied original Olist files.

---


**Phase 4 research and BI-input checkpoint — all revenue forecast results on synthetic data.** The 20,000-opportunity system now includes fair expanding-window comparisons, paired deal- and time-block uncertainty checks, two independently donor-trained benchmark models, and a preliminary 20-seed replication. **20+ automated QA, unit, and leakage tests pass.**

In the 20k, 60-day test universe, expanding-window MAE was **AED 1.685M** for historical horizon-stage rates, **AED 1.894M** for the simple stage+age logistic and **AED 1.777M** for the richer logistic. Neither paired uncertainty check establishes a reliable rich-model revenue-MAE advantage. The observable and hidden-enriched donor-trained models scored AED **2.498M** and AED **2.248M** MAE; the hidden-enriched one had better Brier, but it is **not an exact oracle**. Across **20 independent 2k-deal synthetic universes**, the rich logistic beat stage rates on MAE in only **10/20** runs. Phase 3 adds 20 independent 10k-scale synthetic replications and a sampled conditional-DGP Monte Carlo probability benchmark. A full-universe revenue-MAE oracle is *not* complete.

![Frozen vs expanding model comparison](../figures/phase2_frozen_vs_expanding.png)

**Read the full evidence and limitations:** [`docs/phase2_validation.md`](../docs/phase2_validation.md) and [`docs/true_oracle_design.md`](../docs/true_oracle_design.md).

**Latest checkpoint — on synthetic data:** a 60-day B2B Closed-Won revenue forecasting framework successfully ran with **20,000 synthetic opportunities** and **219,879 point-in-time historical snapshot rows**. The best point-estimate 20k forecast was the horizon-specific historical stage-rate baseline (AED **1,612,130** revenue MAE), versus AED **1,722,285** for the richer calibrated logistic candidate. The paired deal-bootstrap interval for the revenue-MAE difference includes zero, so this run alone does **not** establish a reliable ranking.

The richer candidate scored slightly better on *deal-level probabilities* than the simple logistic at 10k and 20k, but better probability scores did **not** establish superior aggregate revenue forecasts. **All results are on synthetic data.**

## Phase 3: conditional DGP forecast and independent 10k seeds

**Completed independent replications:** 20 × 10,000 synthetic opportunities. Median relative 60-day revenue MAE was **11.23%** for historical stage rates, **10.46%** for simple stage-age logistic, and **9.95%** for rich CRM logistic. Rich logistic beat stage rates in **13/20** independent runs. These comparisons are **on synthetic data**, not real company results. [Details and uncertainty](../docs/phase3_validation.md).

![Full-scale independent seed comparison](../figures/phase3_20_seed_relative_mae.png)


The synthetic simulator now preserves **causal hidden-state checkpoints** in an internal bronze-only journal, and `revenue_engine.conditional_oracle` estimates per-deal 60-day win probabilities by simulating independent, survival-conditioned futures. It is **not yet an all-deal revenue-MAE oracle**. A separate resumable `fullscale_replication` workflow evaluates the same frozen algorithms on distinct 10,000-opportunity universes, using training + validation for all fitted competitors and avoiding test-based tuning. See [`docs/phase3_validation.md`](../docs/phase3_validation.md) and [`docs/true_oracle_design.md`](../docs/true_oracle_design.md).

```bash
# After `python run_phase2.py` or with the complete Phase 2 checkpoint:
python run_phase3.py --oracle-rows 1200 --oracle-mc 256 --seeds 20 --opportunities 10000
pytest -q
```

The runner expects the unchanged 20k snapshot core and regenerates the internal oracle journal when needed. On **1,200 sampled synthetic CRM opportunity-snapshots**, the conditional DGP Monte Carlo benchmark obtained Brier **0.0880** vs **0.0994** for the learned observable-only benchmark. It is a sample-level probability result, **not** a full-universe revenue-MAE oracle. See [`figures/phase3_conditional_probability_sample.png`](../figures/phase3_conditional_probability_sample.png). All findings remain **on synthetic data**.

## The problem

At each historical CRM snapshot, how accurately can a company forecast revenue that will actually become **Closed Won within the next 60 days**, using only information that was available at that date? The full roadmap extends this to 30 and 90 days, and tests calibration, robustness, and external validity.

## Architecture

```text
Synthetic Salesforce-style CRM events (seeded; hidden state isolated)
    -> immutable bronze + clean CRM tables
    -> point-in-time weekly snapshots and leakage QA
    -> five operational/statistical baselines
    -> calibrated richer logistic candidate
    -> frozen chronological revenue backtest
    -> deal-cluster bootstrap and bias/amount diagnostics
    -> results / findings / reproducible evidence

Completed: expanding updates at scale -> learned observable/hidden benchmarks
      -> preliminary multi-seed analysis
Phase 3: sampled conditional-DGP benchmark + 20 independent 10k seeds
Phase 5: Olist conversion-validation run completed on original CSVs
      + Power BI-ready data model (actual .pbix not yet assembled)
Current: real-data evaluation complete; Power BI offline preview complete; native Desktop report and 30/90-day extensions remain
```

## Scale results

See [`docs/scale_validation.md`](../docs/scale_validation.md), [`results/scale_comparison_60d.csv`](../results/scale_comparison_60d.csv), and [`figures/scale_relative_mae_60d.png`](../figures/scale_relative_mae_60d.png).

### Why the history model matters

A frozen horizon-specific historical stage-rate baseline is a hard commercial comparator. We intentionally allow statistical methods to lose; there is no requirement that a richer model always wins. In the currently simulated stable regime, the stage-rate baseline has the lowest point-estimate revenue MAE at 2k, 10k and 20k. Those sizes are distinct synthetic universes under the same seed, **not** independent robustness replications.

## Reproduce from a clean environment

Requires Python 3.11+ (tested on Python 3.13.5) and the declared package dependencies.

```bash
python -m pip install -e '.[test]'
python run_mvp.py --config config/scale20k.yaml
pytest -q
```

The single `run_mvp.py` command generates synthetic events, runs QA, reconstructs snapshots, calibrates and evaluates all models, computes 500 paired deal-bootstrap replicates, and writes the diagnostics. It also accepts `config/scale10k.yaml` or `config/mvp.yaml` (2,000 deals). **Regeneration overwrites that workspace's `data/` and top-level `results/` files.** Store experiment outputs separately before switching scale.

Typical 20k end-to-end run in the tested environment: about **59 seconds** and **983 MB peak RAM**. See `docs/scale_validation.md`. Different machines will vary.

## Quality engineering

- **33** current unit, integrity, benchmark separation, dashboard-audit, and leakage tests pass in the Phase 6 checkpoint.
- Event timestamps are checked against opportunity creation.
- As-of stage, amount, close-date and forecast-category timestamps are retained for audit.
- Same-stage simulator events no longer reset stage age or count as genuine transitions.
- Hidden synthetic-state columns exist only in the separate simulator ground-truth table.
- 60-day labels are scored only for fully observed outcomes in the experiment.
- The train, validation, calibration and untouched test eras are chronologically separated.

## Project boundaries

This is a **research/portfolio demonstration**, not a deployed CRM service and not an evaluation on employer data. No LexisNexis or other confidential data is used. An independent public-data pipeline is now implemented and explicitly marked as a different task; it does not invent missing Salesforce fields or claim that real-company revenue has been validated.

## Current limitations

The initial standalone 10k/20k scale comparison used a single seed, but Phase 3 **subsequently completed 20 independent 10k-opportunity replications**. Expanding-window fairness, time-block uncertainty, a learned observable benchmark and a sampled DGP-conditional Monte Carlo probability benchmark are complete. The full-universe revenue-MAE oracle remains future work. The real Olist test has been evaluated (Phase 5). A four-page offline BI preview is now available (Phase 6), but a native `.pbix` report is **not yet assembled**. Do not describe this checkpoint as production-ready or assume simulated forecasting gains transfer to a real company.

## Phase 2 commands

After reproducing the 20k source run, the commands below reproduce the additional phase-2 comparisons. The first command updates models on matured weekly histories without peeking at later outcomes; the benchmarks use **independent simulated donor seeds**, not the final-test seed.

```bash
python run_update_policy.py
python -m revenue_engine.update_uncertainty --root .
python -m revenue_engine.frozen_stage_sensitivity --root .
python -m revenue_engine.benchmarks --root . --donor-seeds 20 --donor-opportunities 2000 --bootstrap 300
python -m revenue_engine.seed_sweep --root . --seeds 20 --opportunities 2000
```

Outputs are in `results/` and the new `results/benchmarks/`, `results/update_uncertainty/`, `results/frozen_stage_sensitivity/` and `results/seed_sweep/` subfolders. Numerical findings are **on synthetic data**.

## Single-command phase-2 reproduction

From a **clean clone** after installing declared dependencies, this command recreates the 20,000-opportunity synthetic CRM, regenerates the original models and then runs the full phase-2 comparisons:

```bash
python run_phase2.py
```

In a downloaded complete checkpoint that already contains the validated raw data, snapshots, and frozen predictions, use `python run_phase2.py --reuse-core` to retain those source files and rerun only phase 2. On resource-limited machines, the donor/replication counts can be lowered for a **smoke test**, but those outputs must never be presented as the full experiment.

## Phase 4 — independent real data + executive BI inputs

The project now includes a **separate** Olist lead-to-seller recorded-win study and an import-ready **Power BI semantic layer** for the synthetic 60-day forecast backtest. See [`docs/phase4_real_validation.md`](../docs/phase4_real_validation.md), [`docs/phase4_checkpoint.md`](../docs/phase4_checkpoint.md) and [`powerbi/POWER_BI_SETUP.md`](../powerbi/POWER_BI_SETUP.md).

**Do not mix the estimands:** Olist is *recorded 60-day lead conversion*, with no complete Lost labels/amounts. Our main research estimand is *synthetic CRM amount-weighted Closed-Won revenue*. The Olist model has now been evaluated on the uploaded real CSVs: see **Phase 5** above. The original Phase 4 checkpoint contained only a tested runner. Full source inputs can be obtained from the original Kaggle Olist Marketing Funnel page. The public raw data are not bundled.

Power BI CSV exports were generated from the previously validated 20k synthetic test predictions, including 89,939 opportunity-week snapshots, six forecast series, 60 dates, star-schema dimensions, and DAX definitions. A `.pbix` file and dashboard screenshots still require assembling the report in Power BI Desktop.

## Phase 5 — reproduce independent Olist results

Keep the original Kaggle Olist source CSVs locally in `data/external/olist/`. Then:

```bash
python -m revenue_engine.olist_validation \
  --mql data/external/olist/olist_marketing_qualified_leads_dataset.csv \
  --deals data/external/olist/olist_closed_deals_dataset.csv \
  --observation-end 2018-11-14 --out results/real_validation --bootstrap 1000
python -m revenue_engine.olist_reporting \
  --mql data/external/olist/olist_marketing_qualified_leads_dataset.csv \
  --deals data/external/olist/olist_closed_deals_dataset.csv \
  --results results/real_validation --bootstrap 3000
pytest -q
```

See [`docs/phase5_real_validation.md`](../docs/phase5_real_validation.md) for status, caveats and independent results. Historical Phase 4 checkpoint documentation is retained as a prior record; references there to the original CSVs being unavailable are superseded by Phase 5.

## Phase 6 — BI dashboard implementation checkpoint

The Power BI directory now contains a **fully offline four-page interactive QA preview**, `Revenue_Intelligence_Dashboard_Preview.html`, built directly from the 89,939 synthetic opportunity-snapshot rows and the separately aggregated real Olist study. Forecast figures are reconciled with the independent `WeeklyModelAudit` outputs; analytical and real-world pages remain separate. See `powerbi/PHASE6_DESKTOP_BUILD.md` for the actual Power BI Desktop implementation, the downloadable theme, model relationships, measures, and crosschecks. **An actual `.pbix` has not yet been created.** Regenerate the preview with `python -m pip install -e '.[dashboard]' && python -m revenue_engine.dashboard_preview` from the project root.
