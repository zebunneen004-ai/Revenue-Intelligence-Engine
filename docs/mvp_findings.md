# MVP Findings — 60-Day Revenue Forecast

**All numerical results below are on synthetic data. They do not imply equivalent performance at LexisNexis or any real organization.**

## Question

At each weekly CRM snapshot, how accurately can the system forecast the AED value that will become Closed Won during the next 60 days using only information available at that snapshot?

## Design

- Stable synthetic commercial regime
- 2,000 opportunities
- 57 weekly training dates
- 17 validation dates
- 13 calibration dates
- 60 untouched test dates
- Five commercial/statistical baselines
- Candidate: regularized logistic regression using opportunity, activity and stage-history features
- Platt calibration on a dedicated calibration era
- Repeated deals allowed across snapshots to mirror real CRM forecasting
- Point-in-time leakage tests enforced

## First untouched-test result

The richer candidate model **did not beat the strongest revenue baseline**.

| Model | 60-day revenue MAE | Relative MAE |
|---|---:|---:|
| Historical horizon-specific stage rate | AED 326,684 | 17.6% |
| Calibrated stage + stage-age logistic | AED 333,388 | 18.0% |
| Candidate calibrated logistic | AED 421,616 | 22.8% |
| Fixed stage-weighted pipeline | AED 533,020 | 28.8% |
| Rep forecast-category weighting | AED 615,648 | 33.3% |
| Raw close-date-window pipeline | AED 2,825,468 | 152.6% |

The candidate had approximately **29% higher revenue MAE** than the strongest baseline in this first synthetic test.

## Diagnostic A — Is the probability-score gap real?

Point estimates:

- Candidate Brier: **0.0926**
- Stage + stage-age logistic Brier: **0.0942**
- Candidate log loss: **0.3052**
- Stage + stage-age logistic log loss: **0.3124**

However, the paired opportunity-clustered bootstrap does **not** establish a reliable improvement:

- Brier difference (`candidate - simple`), 95% interval: approximately **[-0.0050, +0.0016]**
- Log-loss difference (`candidate - simple`), 95% interval: approximately **[-0.0174, +0.0033]**

Both intervals cross zero. Therefore the project does **not** currently claim that the richer candidate has better deal-level probability predictions.

## Diagnostic B — Bias versus dispersion

Weekly aggregate revenue errors show substantial positive forecast bias:

| Model | MAE | Mean bias | Error SD |
|---|---:|---:|---:|
| Historical stage rate | AED 326,684 | +AED 200,648 | AED 358,604 |
| Stage + stage-age logistic | AED 333,388 | +AED 209,704 | AED 360,937 |
| Rich candidate | AED 421,616 | +AED 336,084 | AED 411,622 |

The candidate overforecasts on roughly **77%** of test snapshot dates. Its poorer revenue result is therefore partly a **systematic overforecasting problem**, not only random weekly noise.

## Diagnostic C — Deal-size concentration

Revenue is materially concentrated in large Won opportunities:

- top 1% of unique Won deals: about **10.1%** of Won revenue
- top 5%: about **26.0%**
- top 10%: about **38.3%**
- top 20%: about **56.9%**
- largest Won deal: about **AED 920k**

The candidate's excess revenue error is concentrated in the largest amount quartile. In that quartile:

- historical stage-rate MAE: about **AED 341k**
- simple logistic MAE: about **AED 348k**
- rich candidate MAE: about **AED 419k**

The candidate also overforecasts that quartile by roughly **AED 306k** on average per weekly snapshot.

A revenue-weighted Brier calculation still gives only a very small point-estimate advantage to the candidate (**0.0916 vs 0.0921**), so amount weighting does not reveal a large hidden probability advantage.

## Diagnostic D — Amount-change sensitivity

Holding opportunity amounts fixed at the snapshot value reduces MAE only modestly:

- Historical stage-rate MAE: **AED 326,684 → AED 323,093**
- Simple logistic MAE: **AED 333,388 → AED 329,213**
- Rich candidate MAE: **AED 421,616 → AED 412,718**

Therefore future amount revisions explain only a small part of the candidate's revenue gap.

## Current interpretation

The first 2,000-opportunity run does **not** support a claim that richer CRM features improve either probability quality or aggregate revenue forecasting. The clearest current issue is that the rich model systematically overforecasts revenue, especially among the largest opportunities.

This is a development-scale result, not the final project conclusion.

## Locked next steps

1. Compare **frozen** versus **expanding-window** update policies on equal terms for Baseline 3 and fitted models.
2. Scale the simulation to roughly **10,000 opportunities**, then 20,000 if runtime is reasonable.
3. Add the **big-data observable-feature benchmark** to estimate the best achievable performance from CRM-visible information.
4. Add the **full-state simulator oracle** to measure the additional advantage of hidden information.
5. Replicate the final Tier-1 experiment across **20+ seeds**.

No additional complex model will be added merely to improve the headline result.

## Fair update-policy comparison

The current frozen deployment was compared with an expanding-window deployment in which the horizon-specific historical stage rates and both logistic models were refreshed using only outcomes that had fully matured by each forecast date. Model hyperparameters remained fixed from the original development process, and each expanding refit used the most recent 13 matured snapshot dates for probability calibration.

| Model | Frozen MAE | Expanding MAE | Change |
|---|---:|---:|---:|
| Historical horizon-specific stage rate | AED 326,684 | AED 320,748 | -AED 5,936 |
| Stage + stage-age logistic | AED 333,388 | **AED 309,215** | -AED 24,174 |
| Rich candidate logistic | AED 421,616 | AED 349,292 | -AED 72,324 |

Updating the fitted models substantially reduces calibration drift and forecast bias, especially for the richer candidate. However, the candidate still does not beat the simpler methods. Under the expanding policy, the simple stage + stage-age logistic is the strongest of these three models.

This means the initial gap was **partly** an update/calibration-drift problem, but not entirely. The result still does not justify adding more complexity before the larger-scale experiment.
