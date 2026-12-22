# Revenue Intelligence Engine

[![CI](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/actions/workflows/ci.yml/badge.svg?branch=v2-commercial-intelligence)](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/actions/workflows/ci.yml)

**Explain pipeline changes. Test how much confidence to place in a 60-day forecast.**

[Pipeline review](docs/V2_PIPELINE_REVIEW.md) · [Forecast replay](docs/V2_FORECAST_RANGES.md) · [Slowdown experiment](docs/V2_RANGE_STRESS.md) · [Power BI](screenshots/)

## When does a forecast range fail?

An 80% range covered **83.5%** of weekly outcomes under stable conditions and **63.8%** after a simulated slowdown. Of 188 misses after the change, **183 fell below the lower bound**. This finding comes from 20 new seed pairs. Each pair contains two 2,000-opportunity simulations. The weeks overlap, so the analysis resamples whole seed pairs.

[![Coverage across 20 seed pairs](screenshots/forecast-stress.png)](docs/V2_RANGE_STRESS.md)

[Read the study and its limitations](docs/V2_RANGE_STRESS.md) · [Inspect the weekly data](results/range_stress/weekly.csv) · [Reproduce the experiment](scripts/replicate_ranges.py)

## V2 · Weekly pipeline review

**Open pipeline rose AED 1.15M. Weighted value fell AED 552k, including AED 357k from a win.**

The other movements netted to −AED 195k. Select **Due without a next step** to find an AED 1.2M deal closing in two weeks without a recorded follow-up.

A manager can follow each movement to the deals behind it, check overdue commitments and separate ownership changes from new business. This example uses 28 fictional opportunities across six Gulf markets and four owners.

**[Download the offline demo](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/raw/refs/heads/v2-commercial-intelligence/examples/v2/pipeline-review.html)** · [90-second walkthrough and formulas](docs/V2_PIPELINE_REVIEW.md) · [Test cases](tests/test_pipeline_review.py)

Open the downloaded HTML in a browser. Select **CRM probability** and look at **DEAL-001**. The seller increased the deal by AED 200k and lowered the recorded probability from 80% to 35%. The review attributes **+AED 115k** to size and **−AED 405k** to probability. Together they explain the **−AED 290k** change on that deal.

![Weekly review showing reconciled weighted pipeline movements and a deal-level action list](screenshots/v2-pipeline-review.png)

Generate the HTML and exact JSON ledger locally with Python 3.11+ from the repository root on this branch.

```powershell
$env:PYTHONPATH = "src"
py -3 -m revenue_engine.pipeline_review --demo --output build/review-demo
Invoke-Item build/review-demo/review.html
```

[Repeat the 21,000-deal volume check](docs/V2_PIPELINE_REVIEW.md#repeat-the-volume-check) across 100 synthetic owners and six markets.

V2 also supports [read-only synthetic Salesforce captures](docs/V2_DEVELOPMENT.md), [audited activity and opportunity creation reports](docs/V2_TOOL_BENCHMARK.md) and [business acceptance scenarios](docs/V2_BUSINESS_ACCEPTANCE.md). The demo needs no account or credentials. CRM weighting is a snapshot metric. The separate forecasting study below evaluates later outcomes.

## V2 · How reliable was the 60-day forecast?

**[Download the forecast replay](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/raw/refs/heads/v2-commercial-intelligence/examples/v2/forecast-ranges.html)** · [Results and method](docs/V2_FORECAST_RANGES.md) · [Reconstruction tests](tests/test_forecast_ranges.py)

Replay 40 decision dates from the simulated V1 study. Compare seven forecasts at two coverage targets and check which historical errors were available on each date. Select **Next miss** to inspect a downside surprise.

Updating the historical stage model’s 80% range made it **20.5% narrower** than freezing its width after 12 eligible errors. It captured **34 of 40** outcomes compared with **37 of 40** for the fixed range. A median correction increased point error. These overlapping windows provide exploratory evidence only.

![Forecast replay showing the 60-day estimates and observed misses](screenshots/v2-forecast-ranges.png)

## V1 · Forecasting research and Power BI

**How much of the current pipeline will close in the next 60 days?**

The forecasting study uses Python and Power BI to examine a simulated Gulf B2B sales team.

The project compares six forecasting methods, tests them on later historical periods, and turns the results into six interactive dashboard pages. It includes the source code, synthetic data, research evidence and a reproducible setup.

**No consistent winner across simulations.** Historical stage rates had the lowest mean absolute error in the 20,000-deal example. Rich logistic regression beat stage rates in 13 of 20 separate 10,000-deal runs. The paired interval for the median difference included zero. [Inspect the seed comparisons](results/fullscale_replication/10000_deals/distribution.csv).

![Executive dashboard — V1 Desktop capture](screenshots/01-executive.png)

> **About the data:** All GCC sales and AED amounts are simulated; no employer or actual GCC company records are included. A separate public Olist study examines lead conversion, not GCC revenue. This is a research demonstration, not a live CRM service.

**Explore:** [All six dashboard screenshots](screenshots/) · [Dashboard tour](#dashboard-tour) · [Research findings](#key-findings) · [Run locally](#run-locally) · [Validation](#verification-and-limitations)

## Highlights

| Research scale | Held-out dashboard | Validation evidence |
|---|---|---|
| 20,000 simulated opportunities | 89,939 opportunity-week rows | V1 release audit passed |
| 219,879 full-history snapshots (archived) | 60 weekly test dates | Zero duplicate deal-date pairs |
| Six forecasting methods | Six native Power BI pages | All six model metrics reconciled |
| 20 independent 10k-deal replications (archived) | AED 125.39M latest pipeline | Chronological label-maturity gaps checked |

## The business question

Sales teams have many open deals, but not every deal becomes a sale. At each weekly checkpoint (a snapshot of the sales pipeline), the engine estimates the value of deals that will close as won over the next 60 days, using only information available at that time. Managers can then compare forecasts with outcomes, review deals that have stayed in the same sales stage, and see where their pipeline is concentrated without adding the same deals across weeks.

## Key findings

### Synthetic held-out experiment

| Forecast method | Weekly revenue MAE | Mean signed bias |
|---|---:|---:|
| Historical stage rates | AED 1.612M | +AED 575 |
| Rich CRM logistic | AED 1.722M | −AED 1.057M |
| Simple logistic | AED 1.723M | −AED 0.958M |
| Fixed stage weighting | AED 6.585M | −AED 6.585M |
| Forecast category | AED 8.144M | −AED 8.144M |
| Raw in-window pipeline | AED 30.634M | +AED 30.634M |

Historical stage rates had the lowest **observed** MAE in this held-out synthetic run. The paired deal-bootstrap interval for rich minus historical MAE was approximately −AED 385k to +AED 614k; it includes zero. This does not establish that one model is reliably better. Across 20 separate 10k-deal synthetic universes, rich logistic beat stage rates in 13 runs, and median relative MAE was 9.95% (rich), 10.46% (simple) and 11.23% (stage rates). Those archived replications were not rerun as part of this release. The results illustrate why simple baselines, calibration, and uncertainty matter.

![Independent synthetic replication results](figures/phase3_20_seed_relative_mae.png)

### Commercial intelligence example

At the final simulated snapshot (25 September 2026), the open pipeline is AED 125.39M across 1,438 opportunities. AED 21.10M (16.8%) has spent at least 90 days in its current stage; this is a review signal, not predicted lost revenue. Realized 60-day revenue is AED 21.39M; historical-stage forecast is AED 20.74M. These are retrospective simulated outcomes, not live forecasts or actual company revenue.

## Dashboard tour

| Page | Decision supported |
|---|---|
| Executive Overview | Compare forecast methods and actual versus predicted 60-day revenue |
| Forecast Accuracy | Inspect MAE, signed bias and model trade-offs |
| Revenue Risk & Pipeline Intelligence | Inspect pipeline by snapshot, stage, market and 90-day aging |
| Commercial Performance | Compare pipeline concentration by region, product, segment and rep |
| Decision Intelligence | Examine signed forecast gaps and prioritize exposure review |
| Methodology & Validation | Understand assumptions, evidence and limitations |

![Model accuracy — V1 Desktop capture](screenshots/02-accuracy.png)

<details><summary>More Desktop previews</summary>

![Pipeline intelligence — V1 Desktop capture](screenshots/03-pipeline.png)
![Commercial segmentation — V1 Desktop capture](screenshots/04-commercial.png)
![Decision intelligence — V1 Desktop capture](screenshots/05-decisions.png)
![Methodology — V1 Desktop capture](screenshots/06-methodology.png)

</details>

Screenshots are cropped from the final V1 Desktop review, with account details and editor panels removed. The pipeline count is abbreviated in the capture; the audited count is 1,438. Screenshots are static; use the native project for interactive exploration. [Offline interactive QA preview](powerbi/Revenue_Intelligence_Dashboard_Preview.html) can also be downloaded and opened locally; it is a separate HTML prototype, not native Power BI.

## Architecture

```mermaid
flowchart LR
  A[Seeded CRM simulator] --> B[Point-in-time weekly snapshots]
  B --> C[Chronological training / validation / calibration]
  C --> D[Six forecast methods]
  D --> E[Held-out 60-day evaluation]
  E --> F[Uncertainty and replication studies]
  E --> G[CSV star schema]
  G --> H[Power BI / DAX]
  H --> I[Executive and commercial review]
```

The fact grain is `(opportunity_id, snapshot_date)`. Forecasts are separate columns, and one actual-revenue column avoids duplication across models. Pipeline measures select one snapshot; MAE and signed bias are averages of weekly aggregate errors across the held-out dates. Chronological gaps allow 60-day outcome windows to mature before the next era. Logistic model features are explicitly selected; final outcomes and hidden simulator state are not model features. See [research methodology](docs/phase2_validation.md), [independent replications](docs/phase3_validation.md), and [data dictionary](docs/data_dictionary.md).

## Run locally

Python 3.11+; Power BI Desktop on Windows for the native report. The bundled synthetic fact CSV allows the report and audit to run without rerunning the research.

```bash
python -m pip install -c constraints.txt -e ".[test,dashboard]"
python -m pytest -q
python scripts/audit_release.py
```

The optional `constraints.txt` records the core package versions used in the documented research environment. It is a partial version constraint, not a complete lockfile. See [tested environment](docs/tested_environment.md).

### Power BI

Extract the entire release first. On Windows, double-click `OPEN_DASHBOARD.cmd`, or run:

```bash
python scripts/prepare_powerbi.py
```

Open `build/powerbi/Revenue_Intelligence_Engine.pbip` in Power BI Desktop and refresh if needed. The script resolves all seven CSV paths from your extracted project and does not overwrite an existing build. See [Desktop setup and release checks](docs/DESKTOP_RELEASE.md). The template deliberately has no local data cache or personal paths; do not open the template directly before preparation.

### Reproduce the synthetic research

```bash
python run_mvp.py --config config/scale20k.yaml
python -m revenue_engine.bi_exports --input results/mvp_test_predictions_60d.csv --out powerbi/data
python scripts/audit_release.py
```

Regeneration overwrites generated files; use a separate copy for experiments. Numerical differences may arise with library versions. The audit is intentionally pinned to the supplied 20k experiment and archived results; it is not a generic audit for arbitrary seeds. Advanced runners, seed sweeps and benchmark details are in the [research checkpoint history](docs/research_checkpoint_history.md).

## Independent real-data study

A separate Olist Marketing Funnel study evaluates **recorded conversion within 60 days**, not revenue. In the archived May 2018 test cohort of 1,303 leads, the historical lead-source model had Brier 0.07038 versus 0.07218 for the overall-rate baseline; raw and calibrated logistic scored 0.07074 and 0.07119. A missing recorded win is not a verified Closed Lost outcome. The original Olist records and individual-level predictions are not distributed. See [findings](results/real_validation/olist_real_data_findings.md) and [source attribution and license](docs/DATA_SOURCES_AND_LICENSES.md). This study was not rerun without the source CSVs.

## Verification and limitations

- [Release audit](docs/RELEASE_AUDIT.md) and [machine-readable results](results/release_audit.json) record independently recomputed CSV metrics and test execution.
- A fresh full synthetic simulation, all archived replications and the Olist experiment were not rerun for this release. Archived results are identified as such.
- The author confirmed that the final six-page report opens, date and forecast filters synchronize, the comparison retains all six models, and refresh succeeds on their Windows installation. This is author-reported Desktop acceptance, not a separately automated runtime test. The portable template excludes local caches and settings.
- Weekly 60-day outcome windows overlap; do not add weekly actual revenue or assume independent forecast errors. Historical stage rates are a strong baseline, not a universal winner. No production or commercial performance improvement is claimed.

## Repository map

`src/` forecasting and simulation · `config/` experiments · `tests/` automated QA · `scripts/` release audit and Desktop setup · `powerbi/` synthetic CSVs and native report template · `results/` aggregate evidence · `figures/` research plots · `screenshots/` Desktop previews · `docs/` methodology.
