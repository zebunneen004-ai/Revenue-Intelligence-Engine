# Revenue Intelligence Engine

**Predict revenue. Understand the sales pipeline. Make better-informed decisions.**

A Python and Power BI research portfolio project designed around a simulated UAE/GCC B2B sales team. It explores how much revenue might close over the next 60 days, which forecasting methods are most reliable, and where sales managers should focus their attention.

## Project highlights

| Research | Dashboard | Validation |
| --- | --- | --- |
| 20,000 simulated opportunities | 89,939 held-out opportunity-week records | 33 Python tests passed in the release audit |
| Six forecasting methods | 60 weekly evaluation dates | Zero duplicate opportunity-date pairs |
| 20 archived independent 10k-deal experiments | Six interactive Power BI pages | All six model metrics reconciled against the supplied CSVs |

## What the research found

| Forecast method | Average absolute weekly revenue error |
| --- | ---: |
| Historical stage rates | AED 1.612M |
| Rich CRM logistic | AED 1.722M |
| Simple logistic | AED 1.723M |
| Fixed stage weighting | AED 6.585M |
| Forecast category | AED 8.144M |
| Raw in-window pipeline | AED 30.634M |

Historical sales-stage rates produced the lowest observed error in the main synthetic experiment. The uncertainty analysis does not establish a universal winner; the richer model beat stage rates in 13 of 20 archived independent simulations. More complex models do not automatically give better forecasts.

## How it works

```mermaid
flowchart LR
    A[Simulated CRM events] --> B[Weekly sales snapshots]
    B --> C[Six forecasting methods]
    C --> D[Historical evaluation]
    D --> E[Power BI dashboard]
    D --> F[Uncertainty analysis]
```

## Dashboard

Executive Overview · Forecast Accuracy · Revenue Risk & Pipeline · Commercial Performance · Decision Intelligence · Methodology & Validation.

## Data and limitations

All GCC sales data and AED amounts are simulated. No employer records are used. A separate archived Olist study examines recorded lead conversion, not GCC revenue. This is a research demonstration, not a live CRM service or evidence of real-company revenue performance.

[Read the release validation summary](docs/RELEASE_AUDIT.md).

## Release status

The author confirmed that the six-page Power BI report renders, date and forecast filters synchronize, all six models remain visible on the comparison page, and data refresh succeeds. The complete V1 source, report template, synthetic inputs, tests, screenshots and reproducibility documentation are prepared for transfer to this repository. The historical simulation and Olist experiments are archived evidence, not newly rerun results.
