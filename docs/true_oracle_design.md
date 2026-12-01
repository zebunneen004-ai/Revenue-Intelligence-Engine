# Full-State Oracle: Implemented Conditional Sampling, Remaining Limits

## What is implemented (Phase 3)

The simulator now records an **oracle-only causal checkpoint** at each stage-event entry, preserving its current stage, path-dependent counts, latent intent/budget/friction/seller skill, event index and contemporaneous amount. No future draws, future waiting times, or terminal outcomes are in this journal. It is not present in the model-facing clean tables.

`revenue_engine.conditional_oracle` finds the latest checkpoint no later than the test snapshot and draws fresh conditional futures under the **same disclosed synthetic duration/transition/amount process**. A stage already in progress has a waiting duration conditioned on exceeding elapsed time. For opportunities at the simulator's final event allowance, it respects the event cap and the fact that the deal is known to be open.

The module estimates a 60-day Won probability and expected realized Won revenue, with Monte Carlo standard errors. Small sampled checkpoints have been evaluated against the pre-existing predictive models on the **same rows**. See `docs/phase3_validation.md` and `results/conditional_oracle/`.

## What it is not

- This **is not** the old donor-trained hidden-enriched booster, which remains a learned statistical proxy rather than an oracle.
- A *sampled* probability comparison is not a full-universe **revenue MAE** benchmark. The latter would require scoring the whole test set and treating repeated snapshots/calibration uncertainty appropriately.
- The conditional **mean** of aggregate future revenue minimizes expected squared error, **not necessarily MAE**. For MAE, the benchmark is the *conditional median of aggregate revenue*, which needs joint future simulation rather than merely summing per-deal means.
- Finite simulation introduces Monte Carlo error and the simulator itself is only synthetic. There are no demonstrated real-enterprise gains.

## Remaining ideal extension

1. Evaluate the conditional DGP Monte Carlo predictor on a larger, representative set of test snapshots and report both Monte Carlo and across-deal uncertainty.
2. For a revenue-MAE information benchmark, simulate *joint* future company outcomes per snapshot and estimate their conditional median. Comparing that MAE with any other model then requires the exact same test universe and loss definition.
3. Keep auditing generator/oracle kernel fidelity if the simulator changes, and ensure the internal journal remains excluded from CRM exports.
