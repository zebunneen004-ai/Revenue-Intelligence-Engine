# Offline management brief (V2)

Use a completed commercial snapshot folder from the read-only extractor.
No new API calls, credentials, third-party services or CRM writes are needed.

PowerShell, from the repository root:

```powershell
$env:PYTHONPATH = "src"
$snapshot = Get-ChildItem "build/salesforce_snapshots" -Directory | Where-Object { Test-Path (Join-Path $_.FullName "commercial_summary.json") } | Sort-Object Name -Descending | Select-Object -First 1
py -3 -m revenue_engine.commercial_brief "$($snapshot.FullName)"
```

Outputs a deterministic management_brief.md beside the source files under
ignored build/. The loader checks all three file hashes, detail-to-normalized
row reconciliation, status totals and five open-pipeline groupings. The
account summary is checked internally only; account-level source rows are
not retained by the current capture. Hashes are integrity fingerprints,
not proof of authenticity. Review flags do not estimate losses. No
week-over-week trend is claimed without different reporting dates.
