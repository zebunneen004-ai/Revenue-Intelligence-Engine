# V2 lead conversion analytical foundation

This checkpoint implements deterministic lead analytics separately from the
existing opportunity snapshot and AI browser. No Salesforce Lead connector,
CRM changes, or AI lead routing yet. Use only the fictional fixture or
explicitly normalized synthetic records.

Lead conversion = distinct converted leads / all distinct leads in the
selected creation cohort at capture. Lead-to-opportunity = leads with a
converted opportunity ID / all distinct leads in that cohort. A conversion
can exist without an opportunity; multiple leads can link to one opportunity.
Neither metric measures closed-won deals. No assumption about employer KPI
definitions or historical conversion events is made.

Source: Salesforce Lead object reference
https://developer.salesforce.com/docs/platform/object-reference/references/standard-objects/object-lead.html
and lead conversion reference
https://developer.salesforce.com/docs/platform/api/guide/sforce-api-calls-convertlead.html

Run from repository root:

```powershell
$env:PYTHONPATH = "src"
py -3 -m revenue_engine.lead_analytics examples/v2/leads.csv --captured-at "2026-12-03T12:00:00+04:00"
```

Expected 10 fictional leads, 5 converted, 4 linked to opportunities,
3 distinct linked opportunity IDs, conversion 50%, lead-to-opportunity 40%.
Date filters are inclusive GST creation dates; conversion status remains the
state at the capture timestamp. The timestamp is operator-supplied, not a
live Salesforce capture. Breakdowns reconcile counts and preserve missing
country/source as explicit buckets. Percentages use Decimal and empty
denominators return null. The CSV hash detects changes, not authenticity.

Next: verify Lead object metadata and read visibility in the personal
Developer Edition. Use separate admin-only synthetic seeding and actual
conversion, then read-only API ingestion and reconcile against admin counts.
Do not widen permissions beyond approved read scope; if converted records
are not visible, do not claim a complete rate. File import and browser
integration remain future milestones.
