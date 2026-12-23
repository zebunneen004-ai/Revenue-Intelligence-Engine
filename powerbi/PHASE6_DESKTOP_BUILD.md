# Phase 6 — Power BI Desktop implementation blueprint

> **Replaced.** This guide was written before the finished report existed. To open the report, follow [Power BI Desktop setup](../docs/DESKTOP_RELEASE.md).

**This is a validated, data-driven dashboard build package, NOT an already-openable `.pbix` file.** The interactive HTML in the same folder is an *offline QA preview* rendered using the exact source exports; it is not a Power BI visualization or a screenshot from Power BI Desktop.

## Your files

- `data/FactOpportunitySnapshot.csv`: 89,939 synthetic opportunity-snapshot rows, 60 weekly periods, one row per opportunity and snapshot.
- `data/DimDate.csv`, `DimModel.csv`, `DimRep.csv`, `DimRegion.csv`, `DimSegment.csv`, `DimProduct.csv`.
- `data/WeeklyModelAudit.csv`: 60 × 6 independent totals; import as a **disconnected QA table** only if needed.
- `olist/OlistModelMetrics.csv`, `olist/OlistCohortRates.csv`, `olist/OlistLeadSourceSummary.csv`: aggregated **real** Olist test statistics only; no original source records or predictions are distributed in the GitHub package.
- `measures.dax`, `additional_measures.dax`: paste individual measures into Power BI Desktop (they are not directly loadable as a file).
- `revenue_intelligence_theme.json`: import via View → Themes → Browse for themes.
- `Revenue_Intelligence_Dashboard_Preview.html`: stand-alone interactive four-page QA preview. Open in an ordinary browser; it uses no network requests.

## 1. Import data

Open a blank report in Power BI Desktop. Get Data → Text/CSV → import the `data/` CSV files above. Select **Load**; set Date columns to Date (not datetime); ensure `amount`, `realized_revenue_60`, all revenue forecast fields and probabilities are Decimal Number. Set `won_within_60` and `stage_age_days` to Whole Number, and `close_date_in_window_60` to True/False.

Import the three aggregate `olist/` CSVs as separate tables. Their date-cohort and probability metrics refer to **real seller lead conversion**, not to AED revenue. Do not create relationships from Olist tables to the synthetic fact or dimensions.

## 2. Relationships

Use single-direction 1 → * relationships FROM dimensions TO `FactOpportunitySnapshot`:

| One-side dimension | Many-side fact |
|---|---|
| `DimDate[date]` | `FactOpportunitySnapshot[snapshot_date]` |
| `DimRep[rep_id]` | `FactOpportunitySnapshot[rep_id]` |
| `DimRegion[region]` | `FactOpportunitySnapshot[region]` |
| `DimSegment[segment]` | `FactOpportunitySnapshot[segment]` |
| `DimProduct[product]` | `FactOpportunitySnapshot[product]` |

**Do not relate `DimModel` or `WeeklyModelAudit` to anything**. `DimModel` is disconnected intentionally; its rows drive the `SWITCH()` revenue measures. `WeeklyModelAudit` is a reconciliation output, not an additional fact to append to opportunity transactions.

## 3. Measures

Create the measures in `measures.dax` and then `additional_measures.dax`, one by one. Set currency formats to AED and relative rates to Percent. **No 30/90-day measures are generated yet**; this is a 60-day dashboard built from the validated 20,000-opportunity simulation's untouched test set.

## 4. Design and layout (recommended canvas: 16:9)

Use `revenue_intelligence_theme.json`, light `#F4F7FB` background, deep navy titles `#102B42`, muted teal for the selected forecasting model, and restrained blue/gray comparisons. Avoid misleading red/green colour coding for uncertainty.

### Page 1 — Executive overview (synthetic)

At top, use a **single-select** `DimDate[date]` slicer and a **single-select** `DimModel[model_name]` slicer. Add four Cards: `Current Snapshot Forecast AED`, `Current Snapshot Actual AED`, `Current Snapshot Bias AED`, `Current Snapshot Pipeline AED`. Then a line chart: X = `DimDate[date]`, Y = `Forecast AED` and `Actual Won Revenue AED`; **turn OFF the single-date slicer's interaction with this line chart** to show the full historical trend (Format → Edit interactions), otherwise the line collapses to one point. Alternative: use a Date slicer with a range on the trend page and a separate disconnected `SelectedSnapshotDate` table for single-date KPI cards.

On a separate model-comparison table, Rows = `DimModel[model_name]`; Values = `Revenue MAE AED`, `Mean Forecast Bias AED`, `Relative Revenue MAE`. If using the single-select Model slicer, disable its interactions with the comparison table to show all models.

**Visible caveat:** *All monetary values are synthetic AED. Each weekly observation forecasts revenue over the following overlapping 60-day window. Do not add these forecasted or actual amounts together across weeks.*

### Page 2 — Forecast accuracy (synthetic)

Slicers: `DimModel[model_name]` single select, and optionally `DimRegion`, `DimSegment`, `DimProduct`, `DimRep`. Cards: `Revenue MAE AED`, `Mean Forecast Bias AED`, `Relative Revenue MAE`. Line chart: `Forecast AED` versus `Actual Won Revenue AED` by week. Column chart: `Forecast Bias AED` by week. Model comparison table as on page 1. `Deal Level Brier` must remain **blank** for models that only output revenue forecasts, not individual win probabilities.

### Page 3 — Pipeline intelligence (synthetic)

Single-select weekly date; cards: `Current Snapshot Open Deals`, `Current Snapshot Pipeline AED`, `Current Snapshot At Risk Deals`, `Current Snapshot Close Date In Window`. Stage bar chart X = `FactOpportunitySnapshot[stage]`, Y = `Current Snapshot Open Deals` (or count distinct opportunity). Region/segment/rep bars use `DimRegion[region]`, `DimSegment[segment]`, `DimRep[rep_id]` as axes, with current-snapshot counts. Set the selected date to one week to avoid counting the same opportunity repeatedly.

**Visible caveat:** Stale here means `stage_age_days >= 90`. This is an aging flag, not a causal intervention estimate or calibrated default probability.

### Page 4 — Independent Olist validation (REAL)

Use **only** the three `Olist...` tables. Cards: total test leads (1,303), recorded 60-day wins (101), observed test rate (7.75%), lowest Brier (0.07038). Bar chart: `OlistModelMetrics[model]` vs `[brier]`. Column chart: `OlistCohortRates[cohort]` vs `[recorded_60d_rate]`. Grouped bars: `OlistLeadSourceSummary[origin]` vs `[observed_rate]`, `[baseline_probability]`. Label these as **recorded seller wins within 60 days**, not revenue and not confirmed Lost outcomes. Keep this page's filters entirely separate from synthetic fact.

## 5. Critical validation before publication

Compare Power BI (using all 60 weekly periods and no commercial slicers) to `forecast_kpi_crosscheck.csv`:

- Historical stage rates: **AED 1,612,130.02** revenue MAE.
- Rich CRM logistic: **AED 1,722,285.07** revenue MAE.
- Simple logistic: **AED 1,723,150.41** revenue MAE.
- Mean realized 60-day won revenue: **AED 22,170,366.33 per weekly forecast date**.

The last quantity is *not* an amount to sum over 60 weeks. The real-data Olist Brier figures should match `olist/OlistModelMetrics.csv` (approximately 0.07038 for the best point-estimate method).

Additional checks: (a) changing DimModel modifies forecast but **not actual**; (b) slicers by region/rep/etc preserve one opportunity-week grain; (c) a single-date snapshot card equals the corresponding `WeeklyModelAudit` value; (d) Olist tables have no relationship with the synthetic model.

## 6. Honest boundaries

- This checkpoint is an **offline HTML dashboard preview plus import-ready Power BI data/model instructions**. An actual `.pbix` must still be built and saved with Power BI Desktop on Windows.
- The public Olist test does not include historical Salesforce opportunity stages, complete Closed Lost labels, or actual B2B contract revenue.
- Some model differences on synthetic data are not significant across independent seeds; dashboard rankings are point estimates rather than statements of established superiority.
- No real employer data are used.
