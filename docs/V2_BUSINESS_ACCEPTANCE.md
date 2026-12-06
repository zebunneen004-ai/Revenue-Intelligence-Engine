# Forecast-category comparison acceptance checkpoint

The operator tested four business-style questions on the synthetic snapshots.
Commit pipeline for the remaining current month returned USD 167,000 across
two opportunities. Natural-language Commit/Best Case comparison, weekly
new pipeline and lead/meeting-to-won conversion were unavailable.

This increment adds an exact bounded comparison grammar for Commit versus
Best Case, open or weighted pipeline, with all close dates, remaining current
month or next 90 days. The phrase "this month" follows the existing analyst
definition (remaining month, excluding overdue), displayed for confirmation.
This is not a claim that the employer defines its month in the same way.
The deterministic planner does not call an LLM or calculate before approval.
Unrecognized additional scopes are not silently discarded.

Weekly snapshot reconciliation exists separately in leadership_brief and
weekly_movement. Existing snapshots do not retain opportunity creation dates
or intermediate field history; newly observed open opportunities cannot
establish newly created pipeline. Actual lead-to-won and meeting-to-won
conversion require distinct event and linkage evidence and are not implemented.
No production data, CRM writes or employer identifiers are included.

Live browser results at e0368c2: remaining December Commit USD 167,000 and
Best Case USD 0 (2 evidence rows); next 90 days Commit USD 671,000 and Best
Case USD 1,355,000 (20 evidence rows). Differences reconcile to reported
totals. CI passed. Record-level 90-day re-summation remains pending.
