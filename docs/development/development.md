# V2 — Commercial Intelligence (development)

*Original design note, written before V2 was merged into main.*

V2 is an independent, synthetic-data implementation of a
weekly commercial review workflow. No company records, internal report definitions,
credentials or company identifiers are included.

## First milestone: auditable pipeline bridge

Input: two normalized CSV snapshots, each containing one row per opportunity ID
with explicit `open`, `won` or `lost` status, amount and currency. Include
observed closures where available; a filtered open-only export cannot distinguish
closures from disappearance. Same scope, same currency, chronologically ordered
dates. Amounts use integer minor units; AED, USD, EUR and GBP are supported initially.
No exchange-rate conversion or inferred Salesforce stage mapping.

Output: opening pipeline, closing pipeline, exact signed contributions and a
record-level evidence ledger. Newly observed open is not necessarily newly created.
Missing is never assumed to be closed lost. Reopened, explicit won/lost, amount
increases/decreases and missing records are separate categories. An observed
closure is a pipeline movement at the opening amount, not a booked-revenue measure.
The operator must confirm the population/filter and snapshot coverage. This engine
cannot independently validate export completeness. Missing records require review.

Run the synthetic demonstration from the repository root after installing the package:

```bash
python -m revenue_engine.v2_pipeline examples/v2/previous.csv examples/v2/current.csv --previous-date 2026-01-02 --current-date 2026-01-09 --scope synthetic-demo --currency AED
python -m pytest tests/test_v2_pipeline.py -q
```

## Next acceptance gates (not implemented yet)

1. Map Salesforce Developer Edition records and CSV exports to a documented
   canonical schema. Validate filter metadata, periods, opportunity types, currencies,
   ID normalization, and pagination/snapshot completeness. Retain raw provenance.
2. Add forecast-category movement, owner/target/activity reports, data quality
   controls and validated V1 forecasts. Forecasts on company data require new
   training and out-of-time validation; synthetic fitted rates are not portable evidence.
3. Create a reporting workflow with deterministic calculations and traceable
   evidence. Add an AI interface only after the underlying calculations reconcile.
   Test numerical grounding, missing-data abstention and authorization boundaries.
4. Demonstrate a personal developer-org API path and a separate file-import path.
   Company deployment and data processing depend on approved infrastructure,
   data policy and IP arrangements. Never publish company information.
5. Evaluate actual reporting time, numerical discrepancies and reviewer usefulness
   in an approved pilot; report measured results, not target savings.

No direct company CRM access is required for the public development milestone.
No writes to CRM, model calls, scheduling, live forecasting or production
deployment are implemented at this stage.
