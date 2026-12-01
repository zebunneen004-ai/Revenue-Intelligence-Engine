# Commercial snapshot (V2)

Run the existing read-only snapshot command with the additional `--commercial`
flag. It retrieves linked synthetic Account billing countries and groups the
same normalized opportunity amounts by market, stage, forecast category,
opportunity type and owner ID. No writes to Salesforce. The existing normalized
four-column CSV is unchanged. Commercial details and summary JSON are written
alongside it in ignored build/; the manifest records separate SHA-256 hashes.

Missing account links, duplicate IDs, unknown markets and unverifiable object
write flags stop export. Missing optional categories are reported as Not set.
The reports are unweighted open pipeline, not predicted revenue. Billing
country is not sales territory. Account and opportunity reads are not atomic.
The synthetic developer environment is the only supported target.

The first live baseline is expected to contain 25 synthetic accounts, 121
opportunities (85 open, 24 won, 12 lost) and USD 7,561,000 open pipeline if
the original seed and test opportunity remain unchanged. These are demo
expectations, not constants enforced in the reporting engine. Real data and
actual week-over-week comparisons are not yet validated.
