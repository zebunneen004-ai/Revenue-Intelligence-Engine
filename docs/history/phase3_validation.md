# Phase 3 — Conditional DGP simulation and independent full-scale seeds

**All numerical findings in this document are on synthetic data.** This is a public portfolio research workflow, not a validated production system.

## What is new

The synthetic simulator now writes `oracle_state_history.csv` **only in bronze**, with a record at each stage-event boundary. It contains static latent variables, the current internal stage, its path-dependent state (visits, regressions, progression streak), the deal amount and the event timestamp. It contains **no future sampled waiting time or random draw, final outcome, or eventual close time**. The clean/CRM layer excludes this record.

The conditional Monte Carlo module (`revenue_engine.conditional_oracle`) as-of joins each test snapshot to the most recent internal event and then independently simulates future transitions. It follows the simulator's specified stage-duration and outcome kernels and its amount-revision process.

A lognormal stage wait is already partly elapsed at the weekly snapshot. If its elapsed time is `e` days, a new draw of the **whole** waiting time must satisfy `wait_days > e`; blindly drawing a fresh unconditional wait would bias predictions. The implementation samples from the truncated lognormal distribution consistent with the original discretized 2–180-day waiting time. At the simulator's 30-event administrative cap, it additionally conditions on the observation that the deal is still open.

For `M` simulated continuations from one checkpoint:

\[
\hat p_{i,60}=M^{-1}\sum_{m=1}^M \mathbf 1(\text{Won}_{im}\text{ within 60d}),
\qquad
\mathrm{MCSE}(\hat p_{i,60})\approx \sqrt{\hat p_{i,60}(1-\hat p_{i,60})/M}.
\]

Amount revisions along each simulated path allow an estimate of future **won revenue**, not just a current-amount-weighted win probability.

### Limits on the oracle claim

- The current analysis uses an **explicitly sampled subset of test opportunity-snapshots**, not all dates and all test opportunities. Its Brier comparison is a diagnostic, **not** a full-universe revenue-MAE information ceiling.
- The conditional **expected aggregate** revenue minimizes conditional squared error. It need not minimize absolute revenue error (MAE), for which the conditional median is optimal.
- Finite Monte Carlo replication contributes simulation error. Each scored row records an estimated Monte Carlo standard error.
- The simulator is a documented research abstraction and has administrative truncation after 30 visits. The oracle reproduces that rule; it is not evidence of real CRM forecasting performance.
- This is not the independently donor-trained hidden-enriched boosting model. The latter is a fitted statistical proxy, not the data-generating conditional probability.
- All of these claims concern **synthetic data**; the external real-world CRM validation and Power BI still remain future work.

## Source-preservation check

After adding internal-state journaling, regenerating the existing seed-2027 20k simulation produced **identical SHA256 hashes** for the previously existing opportunities, stage history, ground-truth, and amount-history CSVs. It adds only the internal journal and does not change the CRM data-generating results.

## Fair full-scale replication

The new resumable module `revenue_engine.fullscale_replication` runs **independent** 10k- (or 20k-) opportunity universes at preset seeds, separately trains and calibrates the frozen logistic models, and compares both against historical horizon-specific stage rates.

For fairness, the stage-rate method and the logistic models both estimate their fitted parameters using the **training + validation eras**; calibration for logistic remains a separate chronological period. Logistic hyperparameters are the same preselected values from the existing checkpoint, without retuning on the new test results.

Results are written **per seed as each run finishes**, then summarized with per-seed revenue-MAE and Brier differences. Independent seeds, not repeated weekly snapshots, are the units for across-universe variation.

Partial seed runs are explicitly exploratory and cannot be presented as completed 20-seed replication.

## Reproduction

From repository root after `python -m pip install -e '.[test]'`:

```bash
# Requires the existing reproducible 20k core checkpoint first.
python -c "from revenue_engine.simulate import run;run('config/scale20k.yaml')"

# Given the original 20k `results/mvp_snapshots_60d.csv` and the new journal:
python -m revenue_engine.conditional_oracle --root . --opportunities 1200 --mc 256 --dates 4

# Resumable independent 10k seeds; defaults to 20 distinct universes.
python -m revenue_engine.fullscale_replication --root . --seeds 20 --opportunities 10000

pytest -q
```

**Important:** Running `simulate.run` overwrites `data/bronze` and `data/clean`. Use `scale20k.yaml` only after the 20k core checkpoint is created, and preserve the original outputs when making comparisons. A clean clone can run `python run_phase2.py` to rebuild the core before the explicit 20k journal regeneration.

## Verified conditional-probability sample — synthetic data

The 20k test universe was sampled at four fixed weekly dates. We independently simulated **256 possible futures for each of 1,200 sampled opportunity-snapshot rows**. These are deal-level win-probability scores; they are **not** full-universe revenue-MAE comparisons.

| Forecast | Brier on same 1,200 rows |
|---|---:|
| Simulator conditional Monte Carlo | **0.087960** |
| Learned hidden-information proxy | 0.089756 |
| Learned observable-only benchmark | 0.099377 |
| Rich CRM logistic | 0.101073 |
| Simple stage-age logistic | 0.104018 |

Opportunity-clustered paired bootstrap (1,000 replicates) for conditional MC minus comparison Brier gave:

- Versus rich logistic: -0.01311, 95% percentile interval [-0.01912, -0.00745].
- Versus observable learned benchmark: -0.01142, interval [-0.01725, -0.00570].
- Versus hidden-enriched learned proxy: -0.00180, interval [-0.00424, +0.00069]; **not distinguishable from zero in this sample**.

The 256-draw Monte Carlo estimate itself also has sampling error. The sample spans just four calendar dates, and deals can share latent account or seller factors; opportunity-clustered intervals need **not** capture all such dependence. These comparisons do **not** justify a claim about a company's best achievable revenue MAE or real-world deployment.

![Same-row conditional probability results](../../figures/phase3_conditional_probability_sample.png)

## Seed replication results


### Completed 20-seed 10k experiment — results on synthetic data

**Twenty independent universes**, each with **10,000 synthetic opportunities**, were tested using the preselected fixed logistic hyperparameters. All three methods used the **same training + validation availability** for their fitted rates/parameters, followed by chronologically separate calibration and untouched test dates. Each seed used its own independently regenerated opportunities, accounts, reps and outcomes.

| Model | Median relative revenue MAE | Best on this many seeds |
|---|---:|---:|
| Historical horizon-specific stage rates | 11.23% | 6 / 20 |
| Stage + stage-age logistic | 10.46% | 5 / 20 |
| Rich CRM logistic | 9.95% | 9 / 20 |

The richer model beat stage rates on revenue MAE in **13/20** runs and the simple logistic in **12/20**. The cross-universe **median rich-minus-stage relative-MAE difference** was **-0.62 percentage points** (95% seed-bootstrap interval **[-1.72, +0.13]**).

For the **absolute AED MAE** difference, the median rich-minus-stage value was **AED -57,174** (95% seed-bootstrap interval **AED -166,209 to 13,952**). These intervals summarize **variation across independently simulated universes**, not evidence of real-enterprise performance.

The median rich-minus-simple **deal-level Brier difference** was **-0.00162** (95% seed-bootstrap interval **[-0.00178, -0.00137]**).

![Independent-seed relative MAE](../../figures/phase3_20_seed_relative_mae.png)

![Across-seed rich-minus-stage error](../../figures/phase3_20_seed_mae_deltas.png)

The raw per-seed metrics, 20 cached individual results, configuration and cross-seed bootstrap intervals are included in `results/fullscale_replication/10000_deals/`. Statistical results are **on synthetic data**, with no employer data involved.

Independent multi-seed findings are written into the preserved per-seed files and final summary under `results/fullscale_replication/10000_deals/`. Report the actual completed count; do not promote partial runs as completed 20-seed evidence.

Final numerical results and sample size are recorded in:

- `results/conditional_oracle/summary.json`
- `results/conditional_oracle/sampled_probability_comparison.csv`
- `results/fullscale_replication/10000_deals/summary.json`
- `results/fullscale_replication/10000_deals/per_seed_model_metrics.csv`

Any reported comparisons must use the actual saved outputs, not illustrative or estimated values.
