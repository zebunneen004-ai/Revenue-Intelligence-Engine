# Local commercial dashboard (V2)

Generate an interactive HTML report from a completed commercial snapshot:

```powershell
$env:PYTHONPATH = "src"
$snapshot = Get-ChildItem "build/salesforce_snapshots" -Directory | Where-Object { Test-Path (Join-Path $_.FullName "commercial_summary.json") } | Sort-Object Name -Descending | Select-Object -First 1
py -3 -m revenue_engine.commercial_dashboard "$($snapshot.FullName)"
Invoke-Item (Join-Path $snapshot.FullName "commercial_dashboard.html")
```

The HTML runs locally in a modern browser, with no server, credentials,
external libraries or network requests. It filters open opportunities by
billing country, stage, forecast category and type, recalculating all
selected totals using integer minor units (JavaScript BigInt). The capture
context and closed-deal win rate remain unfiltered and are labelled.
The HTML contains local synthetic opportunity IDs, so it remains in ignored
build/ and must not be distributed as a company-data dashboard.

The Python loader validates file hashes and opportunity totals before
rendering. The HTML payload is inert JSON and all record-derived DOM text
is assigned with textContent. Browser behavior still requires a manual
acceptance check; the Python tests check payload and escaping, not actual
browser execution. This is a first interface milestone, not a deployed
multiuser app or an AI assistant. No real company data is supported.

The executive highlights section is generated directly from the same verified
snapshot (not a separately cached insights file). It is explicitly unfiltered;
the review priorities and opportunity table below the filters remain filtered.
Each finding has expandable evidence with exact amounts and IDs; the browser
checks its evidence count and value. Empty selections display N/A for missing
classification rather than 0/0. This remains a deterministic offline report;
weekly commentary, LLM and predictive risk are not implemented by this change.
