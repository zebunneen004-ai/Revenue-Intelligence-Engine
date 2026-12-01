# V2 synthetic snapshot export

After the read-only smoke test passes, check Setup > Company Information for the
organization's currency configuration. Do not infer currency from a dollar symbol.
For a confirmed USD single-currency developer org, run from the repo root:

```powershell
$env:PYTHONPATH = "src"
py -3 -m revenue_engine.salesforce_snapshot --domain "https://YOUR-DEVELOPER-DOMAIN.develop.my.salesforce.com" --currency USD --confirm-single-currency
```

The flag is an operator declaration, not independent org configuration verification.
Where CurrencyIsoCode is exposed, every record must match the specified currency.
Mixed currencies, null amounts, unrecognized status flags, duplicate IDs and
incomplete query pagination fail instead of silently altering figures.

The exporter uses the existing read-only OAuth client and stores a dated
opportunities.csv and SHA-256 manifest under ignored build/salesforce_snapshots.
It queries all visible synthetic-prefixed opportunities across stages, including
closures. It does not establish org-wide completeness, reconstruct historical
snapshots, load accounts, or write Salesforce records. Actual capture timestamps
are recorded; the reporting date is Gulf Standard Time. Reconciliation requires
matching scopes and two distinct dates. No fabricated historic capture dates.
Do not use this version with company systems or publish output records.
