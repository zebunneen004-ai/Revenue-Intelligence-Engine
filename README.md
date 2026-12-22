# Revenue Intelligence Engine

[![CI](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/actions/workflows/ci.yml/badge.svg)](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/actions/workflows/ci.yml)

**Explain pipeline changes. Test how much confidence to place in a 60-day forecast.**

[**Pipeline review**](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/raw/refs/heads/v2-commercial-intelligence/examples/v2/pipeline-review.html) · [**Forecast replay**](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/raw/refs/heads/v2-commercial-intelligence/examples/v2/forecast-ranges.html) · [V2 code and walkthroughs](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/tree/v2-commercial-intelligence)

Download either HTML file and open it in a browser. Both use synthetic data and work offline.

- **Weekly review** · Weighted pipeline fell AED 552k. A win removed AED 357k from open pipeline. Other changes netted to −AED 195k. Inspect the deals behind each change.
- **Forecast replay** · Compare seven methods across 40 dates and investigate individual misses.

### When does the forecast break down?

In 20 fresh pairs of simulations, the 80% planning range covered 83.5% of outcomes under stable conditions and 63.8% after a slowdown. [Study, data and reproduction steps](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/blob/v2-commercial-intelligence/docs/V2_RANGE_STRESS.md)

![Simulated 60-day coverage in stable and slower sales conditions](screenshots/forecast-stress.png)

## Forecasting research and Power BI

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
