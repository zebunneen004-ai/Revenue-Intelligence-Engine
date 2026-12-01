"""Build synthetic 60-day forecasting Power BI-ready star-schema inputs.

The source is the already frozen *synthetic* test predictions. The output
contains no real customer records. Each opportunity/snapshot appears once;
models remain separate columns to prevent duplicating actual revenue.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

MODEL_COLUMNS = {
    "Raw in-window pipeline": "baseline_1_raw_inwindow_revenue",
    "Fixed stage weighting": "baseline_2_stage_weighted_revenue",
    "Historical stage rates": "baseline_3_hist_stage_revenue",
    "Forecast category": "baseline_4_forecast_category_revenue",
    "Simple logistic": "baseline_5_stage_age_logit_revenue",
    "Rich CRM logistic": "candidate_logit_calibrated_revenue",
}
DIMENSIONS = ["rep_id", "region", "segment", "product"]
FACT_FIELDS = [
    "opportunity_id", "account_id", "snapshot_date", "rep_id", "region", "segment", "product",
    "stage", "forecast_category", "amount", "stage_age_days", "opportunity_age_days",
    "won_within_60", "realized_revenue_60", "close_date_in_window_60",
    "baseline_5_stage_age_logit_prob", "candidate_logit_calibrated_prob",
] + list(MODEL_COLUMNS.values())


def build_powerbi_inputs(source: Path, output: Path) -> dict:
    data = pd.read_csv(source, low_memory=False)
    missing = set(FACT_FIELDS) - set(data)
    if missing:
        raise ValueError(f"Missing synthetic prediction columns: {sorted(missing)}")
    if data[["opportunity_id", "snapshot_date"]].duplicated().any():
        raise ValueError("Duplicate opportunity and snapshot combination")
    if data["realized_revenue_60"].lt(0).any() or data["amount"].lt(0).any():
        raise ValueError("Negative revenue/deal amount")
    fact = data.loc[:, FACT_FIELDS].copy()
    fact["snapshot_date"] = pd.to_datetime(fact["snapshot_date"], errors="raise").dt.date.astype(str)
    if fact["won_within_60"].isna().any():
        raise ValueError("Missing horizon labels")
    output.mkdir(parents=True, exist_ok=True)
    fact.to_csv(output / "FactOpportunitySnapshot.csv", index=False)
    model = pd.DataFrame([{"model_name": name, "forecast_column": col} for name,col in MODEL_COLUMNS.items()])
    model.to_csv(output / "DimModel.csv", index=False)
    for col in DIMENSIONS:
        name = {"rep_id":"DimRep","region":"DimRegion","segment":"DimSegment","product":"DimProduct"}[col]
        pd.DataFrame({col: sorted(fact[col].dropna().astype(str).unique())}).to_csv(output / f"{name}.csv", index=False)
    pd.DataFrame({"date": sorted(fact.snapshot_date.unique())}).to_csv(output / "DimDate.csv",index=False)

    # Auditor-friendly weekly fact: one row per model per snapshot.
    weekly = fact.groupby("snapshot_date", as_index=False).agg(
        actual_aed=("realized_revenue_60", "sum"),
        open_pipeline_aed=("amount", "sum"),
        deal_snapshots=("opportunity_id", "size"),
        wins_within_60d=("won_within_60", "sum"),
        **{col:(col,"sum") for col in MODEL_COLUMNS.values()}
    )
    rows=[]
    for name, col in MODEL_COLUMNS.items():
        sub = weekly[["snapshot_date", "actual_aed", "open_pipeline_aed", "deal_snapshots", "wins_within_60d", col]].copy()
        sub = sub.rename(columns={col:"forecast_aed"})
        sub["model_name"] = name
        sub["bias_aed"] = sub.forecast_aed - sub.actual_aed
        sub["absolute_error_aed"] = sub.bias_aed.abs()
        rows.append(sub)
    audit = pd.concat(rows, ignore_index=True).sort_values(["snapshot_date", "model_name"])
    audit.to_csv(output / "WeeklyModelAudit.csv", index=False)
    manifest={
        "source_kind":"synthetic CRM test-snapshot predictions",
        "target":"amount-weighted Closed Won within 60 days",
        "rows_fact":len(fact),
        "unique_opportunities":int(fact.opportunity_id.nunique()),
        "snapshot_dates":int(fact.snapshot_date.nunique()),
        "models":list(MODEL_COLUMNS),
        "row_grain":"(opportunity_id, snapshot_date)",
        "summation_warning":"Realized revenue is not duplicated across models in FactOpportunitySnapshot. Never sum weekly actuals across WeeklyModelAudit without filtering one model.",
    }
    (output / "export_manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input",required=True,type=Path)
    ap.add_argument("--out",default=Path("powerbi/data"),type=Path)
    a=ap.parse_args()
    print(json.dumps(build_powerbi_inputs(a.input,a.out),indent=2))

if __name__ == "__main__":
    main()
