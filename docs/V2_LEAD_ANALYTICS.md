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

## Read-only Lead preflight

Run with the existing dedicated read-only OAuth integration credentials and personal
Developer Edition domain. The CLI prompts for credentials without echoing them.
The query is restricted to Company beginning `SYN - LEAD - `, a new synthetic
seed namespace. Only aggregate visibility counts and permission results are printed.
Zero rows is expected before seeding, but cannot establish coverage or a conversion rate.
Do not enable write permissions or use admin credentials to bypass the checks.
A blocked result is a diagnostic, not a reason to widen access automatically.
The Salesforce permission named View and Edit Converted Leads warrants particular
care: compare converted visibility with administrator counts before deciding how
to handle missing coverage without compromising least privilege.

```powershell
$env:PYTHONPATH = "src"
py -3 -m revenue_engine.salesforce_lead_preflight --domain "https://YOUR-DEV-DOMAIN.develop.my.salesforce.com"
```

No live API test has yet been performed for this module. It does not import data,
verify a conversion percentage, or connect the Lead module to the browser.

## Administrator-only synthetic seed (stage 1)

Operator-reported read-only preflight passed with all required fields, no
object create/update/delete rights, and zero matching leads. Administrator
LeadStatus query confirmed the three non-converted statuses and Closed - Converted.
The seed script inserts 120 fictional Leads only, 20 per GCC country, using
three active source values and three non-converted statuses. It does not set
historical creation dates or assign multiple owners. It rejects a nonempty seed
namespace and non-Developer Edition org; DML and post-insert assertions execute
in a single anonymous Apex transaction. Org-specific validation/automation may
still affect execution. Verify the exact personal org alias before running:

```powershell
sf apex run --target-org RevenueIntelDev --file scripts/salesforce/seed_leads.apex
sf data query --target-org RevenueIntelDev --query "SELECT Country, IsConverted, COUNT(Id) FROM Lead WHERE Company LIKE 'SYN - LEAD - %' GROUP BY Country, IsConverted ORDER BY Country"
```

This is an explicit administrator write action, not part of the read-only app.
No conversions are performed yet. Check admin and read-only visibility before
converting a controlled subset. Conversion can create related records; isolate
those from the existing opportunity and account analytics scope and reconcile
before/after counts. The Apex script has not been executed or compiled in a live org.
