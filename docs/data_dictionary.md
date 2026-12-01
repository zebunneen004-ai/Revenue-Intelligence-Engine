# Data Dictionary — MVP

All analytical results are on synthetic data.

| Table | Field | Meaning | Grain | CRM-visible? | Model feature? |
|---|---|---|---|---|---|
| accounts | account_id | Synthetic account key | Account | Yes | Join key only |
| accounts | region | Commercial region | Account | Yes | Yes |
| accounts | segment | SMB / Mid-Market / Enterprise | Account | Yes | Yes |
| accounts | industry | Synthetic industry | Account | Yes | Optional |
| reps | rep_id | Synthetic seller key | Rep | Yes | Join key only |
| reps | rep_team | Seller team | Rep | Yes | Yes |
| opportunities | opportunity_id | Synthetic opportunity key | Opportunity | Yes | Never as predictor |
| opportunities | product | Product family | Opportunity | Yes | Yes |
| opportunities | created_at | Opportunity creation time | Opportunity | Yes | Derived age only |
| amount_history | amount | Point-in-time opportunity amount | Opportunity event | Yes | Yes, as-of snapshot only |
| close_date_history | close_date | Rep-entered expected close date | Opportunity event | Yes | Baseline filtering / later feature sensitivity |
| forecast_history | forecast_category | Pipeline / Best Case / Commit | Opportunity event | Yes | Baseline 4 only in MVP |
| stage_history | stage | Commercial stage | Opportunity event | Yes | Yes, as-of snapshot only |
| activities | activity_type | Meeting / Email / Call | Activity | Yes | Aggregated only |
| ground_truth | hidden_intent | Latent buying intent | Opportunity | No | **Never** |
| ground_truth | hidden_budget_quality | Latent budget readiness | Opportunity | No | **Never** |
| ground_truth | hidden_procurement_friction | Latent procurement friction | Opportunity | No | **Never** |
| ground_truth | hidden_rep_skill | Latent seller effectiveness | Opportunity | No | **Never** |
| ground_truth | hidden_rep_optimism | Latent forecast optimism | Opportunity | No | **Never** |
| ground_truth | hidden_logging_propensity | Latent CRM logging probability | Opportunity | No | **Never** |


## Derived snapshot fields (corrected definition)

| Field | Definition | Feature? |
|---|---|---|
| `snapshot_date` | Historical Friday on which the opportunity was open | Evaluation key, not direct raw future outcome |
| `stage_age_days` | Days since the **last actual change of stage**; same-stage repeat events do not reset age | Yes |
| `stage_changes` | Number of observed **actual stage changes** before or at snapshot | Yes |
| `stage_regressions` | Number of changes to an earlier active stage | Yes |
| `amount_observed_at` | Timestamp of amount value used at snapshot | QA only |
| `close_date_observed_at` | Timestamp of close-date estimate used at snapshot | QA only |
| `forecast_observed_at` | Timestamp of forecast category used at snapshot | QA only |
| `final_status`, `closed_at`, `realized_revenue_60` | Future outcome/target columns retained solely for evaluation | **Never as predictors** |

## Internal conditional-oracle journal (synthetic ground truth only)

The following fields are **never** loaded into CRM model features, Salesforce, or ordinary clean tables. They exist only in `data/bronze/oracle_state_history.csv` for controlled DGP-conditional simulations.

| Field | Meaning | Grain | CRM-visible? | Model feature? |
|---|---|---|---|---|
| `entered_at`, `event_index`, `stage` | Last internal stage-event checkpoint at or before snapshot | Internal opportunity event | Internal journal only | Never |
| `stage_visits_prospect`, `stage_visits_develop`, `stage_visits_propose`, `stage_visits_contract` | Path-dependent state needed to resume the true synthetic process | Internal opportunity event | No | Never |
| `regressions`, `progression_streak` | Internal dynamic state; differs from some CRM-visible summaries | Internal opportunity event | No | Never |
| `current_amount` | Simulator's unrounded current amount, not a future amount | Internal opportunity event | Internal journal only | Never |
| `hidden_intent`, `hidden_budget_quality`, `hidden_procurement_friction`, `hidden_rep_skill` | Latent factors that affect transition and waiting-time rules | Internal opportunity event | No | Never |

The journal omits the already-drawn future wait, transition outcome, and future amount revisions. The conditional simulation redraws their possible futures independently.
