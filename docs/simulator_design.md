# Simulator Design (Stage 1)

The simulator is intentionally *not* a Markov/logistic model disguised as data generation. It creates a CRM-facing observable layer and a separate hidden ground-truth layer.

## Mechanisms

| Mechanism | Implementation | CRM-visible? |
|---|---|---|
| Non-Markov stage movement | Transition risk depends on regression count, repeated stage visits and progression streak | History is visible; generated dependence is not handed to models |
| Time in stage | Waiting time depends on current stage, latent account friction, rep skill, regime and prior path | Entry timestamps visible |
| Rep heterogeneity | Hidden skill, optimism and logging propensity | Rep ID visible; latent parameters hidden |
| Regime shift | Post-shift lower conversion and longer cycle times | Calendar visible; regime label hidden |
| Latent factors | Intent, budget quality, procurement friction | Hidden |
| Missing activity | True interactions are logged with rep-specific probability | Only logged activities visible |
| Noisy activity | Extra logged calls/emails unrelated to progression | Visible, importance hidden |
| Close-date pushing | Reps revise close dates probabilistically as deals age/slip | Revision history visible |
| Amount evolution | Commercial amount revisions during the lifecycle | Revision history visible |
| Seasonality | Opportunity creation varies by month | Calendar visible |
| Stage skipping/regression | Some deals skip forward or move backward | Stage history visible |

## Ground-truth isolation

`data/bronze/ground_truth.csv` contains simulator-only variables. No column prefixed `hidden_` or `true_` is allowed in `data/clean/`; QA fails if leakage occurs.

## Stage 1 success criteria

1. Fixed seed reproduces identical data.
2. Referential integrity holds across Accounts, Reps and Opportunities.
3. All event timestamps occur on/after opportunity creation.
4. Closed status matches terminal stage history.
5. Hidden simulator variables do not enter model-facing clean tables.
6. The generated data contains repeated stage visits/regressions, so the process is not memoryless by construction.
