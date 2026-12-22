# V2 synthetic Salesforce seed (development)

This generator creates 24 fictional accounts and 120 opportunities across six GCC
markets, with reproducible amounts and a deliberately varied stage/status mix.
It does not connect to Salesforce or modify any records. The initial batch fits
the 200-record sObject tree limit. The USD amount assumption is specific to the
confirmed single-currency developer environment. It is not actual company data.

From the repository root:

```powershell
$env:PYTHONPATH = "src"
py -3 -m revenue_engine.salesforce_seed --as-of 2026-12-02
```

Outputs: ignored build/salesforce_seed/seed.json and manifest.json. The manifest
covers the seed batch only, not pre-existing records. Do not mistake the reference
date for a historical Salesforce snapshot capture timestamp.

For loading, use a separately authorized Salesforce CLI administrator session
in the personal Developer Edition only. Keep the ingestion integration user
read-only. Before importing, verify the target organization, active Opportunity
stage picklist values, account country configuration and record counts matching
the batch prefix. Tree insertion is not idempotent: if any matching batch
records exist or a previous import was attempted, reconcile them before retrying.
Do not use on an employer environment. After validation, the intended CLI command
is sf data import tree --files build/salesforce_seed/seed.json --target-org <verified-dev-alias>.
The actual import and post-load read-only reconciliation remain pending.
