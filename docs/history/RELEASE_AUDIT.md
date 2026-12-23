# Release audit | 1 December 2026

> **Older release.** This records the state on 1 December 2026. Current checks run [in CI](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/actions/workflows/ci.yml).

## Executed in the release environment

- Existing Python test suite: **33 passed** (`PYTHONPATH=src python -m pytest -q`).
- Independently recomputed weekly aggregate MAE, bias, RMSE and relative MAE for all six models; matched `results/mvp_revenue_metrics_60d.csv` and all 360 weekly model rows in `WeeklyModelAudit.csv`.
- Checked 89,939 rows, 6,992 unique opportunities, 60 dates, no duplicate deal-date keys or missing values, finite nonnegative money amounts, binary outcome labels, valid probability bounds, age constraints, logistic forecast = amount × probability, and dimension key consistency.
- Checked date coverage and 60-day horizon maturity gaps between train, validation, calibration and test eras, and final maturity before simulation end. Reviewed explicit feature lists, as-of event joins and leakage guards in `mvp.py` and `snapshots.py`; these support the intended temporal design but are not proof of the absence of every possible leakage mechanism.
- Latest-date pipeline, actual revenue, aged exposure and each commercial grouping reconcile; independent audit output is `results/release_audit.json`.
- Tested the source-path preparation script on all seven input files. The public package excludes the local Power BI cache, original Olist inputs and individual Olist predictions.

## Not executed

- Full fresh 20k synthetic generation and training, 20 independent 10k universes, conditional Monte Carlo and Olist fitting were not rerun for this release. Their documented metrics are retained as archived research evidence. The source-level review is not a comprehensive security or model-risk audit.
- Power BI Desktop is unavailable in the release environment. Prior six-page rendering was confirmed by the user's screenshot; the release edits need Windows refresh and final interaction testing. `docs/DESKTOP_RELEASE.md` gives the expected values and acceptance steps.
- No live production validation, external GCC revenue validation, or recruiter outcome claim.

Static PBIR validation: six ordered pages, 63 visual definitions (four hidden synced slicers), JSON parsing, unique visual IDs, canvas boundaries, artifact paths and original field bindings passed. DAX expressions and relationships are unchanged; only currency display formatting changed in the semantic model. The 33 Python tests and independent CSV audit were rerun and passed. Screenshot previews are from the preceding Desktop build. No final Power BI runtime test was performed.

## Author-reported Desktop acceptance — 1 December 2026

After the release audit, the author confirmed all six pages rendered, forecast and date slicers synchronized, the model comparison retained all six models, refresh succeeded, and the project was saved. The six cropped dashboard captures are from the final wording review. This is an author-reported Windows check, not an independently automated Power BI runtime test.
