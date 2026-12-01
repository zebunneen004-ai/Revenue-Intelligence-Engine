# Enriched synthetic batch (V2)

Generate locally with PYTHONPATH=src and
`py -3 -m revenue_engine.salesforce_enriched_seed --as-of 2026-12-02`.
Output: build/salesforce_enriched_seed/seed.json, manifest.json, expected.json.
The separate prefix SYN - V2 Enriched 02 avoids overlap with the baseline.
No CRM calls are made. Before any import, verify target Developer Edition
and absence of the batch; check actual post-import field values against
expected.json. Stage/forecast combinations use verified org picklist values,
but only the individual Commit override has been live-tested so far.
Product labels are fictional opportunity-name suffixes, not line items.
No users, activity history or actual predictive training data are generated.
All 144 tree records fit within the 200-record composite tree limit, subject
to the target's import behavior. Existing records are not part of the batch.
