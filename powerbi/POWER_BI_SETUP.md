# Power BI build guide — synthetic 60-day Revenue Intelligence Engine

> **Replaced.** This guide was written before the finished report existed. To open the report, follow [Power BI Desktop setup](../docs/DESKTOP_RELEASE.md).

**Status:** import-ready synthetic outputs are generated. This repository does *not* contain an actual `.pbix` file. The model and visuals must be assembled and checked in Power BI Desktop. This design does not present itself as a live Salesforce integration.

## 1. Files to import (Get Data > Text/CSV)

Import files in `powerbi/data/`:

- `FactOpportunitySnapshot.csv`: **89,939** records, exactly one row per (opportunity_id, weekly snapshot). Contains all six model forecasts as separate columns and **one** realized revenue value per row.
- `DimDate.csv`, `DimRep.csv`, `DimRegion.csv`, `DimSegment.csv`, `DimProduct.csv`: business slicer dimensions.
- `DimModel.csv`: a disconnected, single-selection model slicer.
- `WeeklyModelAudit.csv`: 60 × 6 model/date auditable aggregate rows. Use it *only for validation or a dedicated trend visual with a single model filter*; don't relate it to the fact and accidentally multiply actuals.

Set `DimDate[date]` and `FactOpportunitySnapshot[snapshot_date]` to Date (not Date/Time); monetary fields to Decimal Number; `won_within_60` to Whole Number. Consider importing full forecasts as Fixed Decimal if currency precision is required.

## 2. Relationships (single direction)

All 1-to-many, single-direction, from dimensions to `FactOpportunitySnapshot`:

- `DimDate[date]` → `FactOpportunitySnapshot[snapshot_date]`
- `DimRep[rep_id]` → `FactOpportunitySnapshot[rep_id]`
- `DimRegion[region]` → `FactOpportunitySnapshot[region]`
- `DimSegment[segment]` → `FactOpportunitySnapshot[segment]`
- `DimProduct[product]` → `FactOpportunitySnapshot[product]`

**No relationship for `DimModel`.** It is used by SWITCH measures. Do not create a relationship between `WeeklyModelAudit` and the fact; hide the audit table if used only for QA.

## 3. Measures

Create measures from [`measures.dax`](measures.dax) one by one; Power BI cannot import a `.dax` file directly. Set `DimModel[model_name]` slicer to **single select**.

**Critical measure rule:** opportunities reappear across weeks. Show `Current Snapshot ...` cards only when the Date slicer selects one week; for trends, plot `Forecast AED` and `Actual Won Revenue AED` at **week-level**, never total across dates. The `Revenue MAE AED` measure correctly averages the **absolute aggregate error at each snapshot**, not absolute deal-level errors.

## 4. Dashboard pages

1. **Executive overview:** weekly date selector, model selector, Current Snapshot Forecast AED / Actual / Pipeline / Open Deals, line chart by date, visible caveat: *synthetic data; overlapping 60-day windows*.
2. **Forecast accuracy:** weekly forecast vs realized; Revenue MAE AED, Mean Forecast Bias AED, Relative Revenue MAE, Deal Level Brier for two logistic models. Add a model comparison table from `WeeklyModelAudit` filtered to one model at a time, or create independent measures.
3. **Pipeline aging and risk:** stage and stage-age distributions, opportunities with `stage_age_days >= 90`, close-date in/out window, regional/segment breakdowns. These are synthetic aging indicators, not causal risk interventions.
4. **Commercial performance:** reps, products, regions, segments. Avoid describing signed deals as actual employer customer revenue.

## 5. Final quality checks

- Choose one snapshot date, one model. `Forecast AED` should equal the corresponding WeeklyModelAudit forecast; `Actual Won Revenue AED` should equal WeeklyModelAudit actual exactly (within floating-point tolerance).
- The model selector changes forecast measures but **not actuals**.
- Rep/segment/region filters partition the same snapshot without duplicate records.
- Multiweek reporting uses **mean weekly revenue** or MAE; never presents sum of overlapping 60-day windows as a period revenue total.
- Ensure date slicer single-select for pipeline inventory cards.

## 6. Scope boundary

The Olist real-world study is **lead conversion**, not amount-weighted revenue, and should be on a separately labeled page/table if imported later. Never blend Olist lead counts with synthetic AED revenue.

## 7. Source-only ZIP users

The lightweight GitHub-ready ZIP excludes `FactOpportunitySnapshot.csv` (19 MB) and the original external Olist files. Use the complete Phase 4 ZIP for immediate Power BI import, or regenerate the fact from Phase 3 complete checkpoint's `results/mvp_test_predictions_60d.csv`:

```bash
python -m revenue_engine.bi_exports \
  --input /path/to/phase3/revenue-intelligence-engine/results/mvp_test_predictions_60d.csv \
  --out powerbi/data
```

## Phase 5: real-world study as a separate report page

The original Olist CSVs have now been evaluated. For aggregate, publication-safe real-data tables and instructions, see [`olist/OLIST_PAGE_GUIDE.md`](olist/OLIST_PAGE_GUIDE.md). Do **not** connect real Olist lead conversion to any synthetic AED amount tables. The `.pbix` report remains to be assembled in Power BI Desktop.
