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

## Administrator-only actual conversion (stage 2)

Operator verified all 120 seeded leads through both admin and read-only queries,
20 per GCC country, zero converted. The next guarded script converts exact seed
IDs derived from the company namespace. Targets by country in seed order:
5, 7, 4, 8, 12, 9; opportunity-linked targets 3, 5, 2, 6, 8, 6.
Expected totals: 45 converted, 75 unconverted, 30 opportunity-linked, 15
converted without opportunity. Conversion rate 37.5%; lead-to-opportunity 25%.

This intentionally creates 45 separate accounts, 45 contacts and 30 opportunities.
Account and opportunity names begin RI Lead Conversion - (not SYN -), so the
existing pipeline connector does not ingest them. The transaction checks original
SYN - account/opportunity membership and selected captured fields before/after;
assertion failure rolls back synchronous DML. Org automation or asynchronous
side effects are not ruled out. Do not rerun after success, or after ambiguous
failure before checking actual records. No writes in the application itself.
Run only in the personal Developer Edition administrator alias:

```powershell
sf apex run --target-org RevenueIntelDev --file scripts/salesforce/convert_leads.apex
sf data query --target-org RevenueIntelDev --query "SELECT Country, IsConverted, COUNT(Id) FROM Lead WHERE Company LIKE 'SYN - LEAD - %' GROUP BY Country, IsConverted ORDER BY Country"
```

The script has not yet been compiled or executed in the org. After admin
verification, rerun the read-only preflight to compare converted and linked
counts. Do not enable converted-lead edit or other write permissions to
resolve visibility without separately checking effective privileges.

## Read-only capture (stage 3)

Operator reported successful actual conversion: 120 leads, 45 converted, 30 linked,
15 converted without opportunity; admin country counts matched the seed design.
Read-only preflight returned the same aggregate counts with all write flags false.
The conversion transaction reported unchanged original pipeline membership and
selected fields. No general org-wide coverage or ongoing pipeline guarantee.

Run the new capture CLI using the read-only OAuth credentials:

```powershell
py -3 -m revenue_engine.salesforce_lead_snapshot --domain "https://YOUR-DEV-DOMAIN.develop.my.salesforce.com"
```

The fixed experiment is reconciled by synthetic company key, country, conversion
status and linked-opportunity presence before saving normalized rows under
build/lead_snapshots. Rates are calculated from captured rows, not target rates.
Expected 37.50% and 25.00%. Manifest includes capture times, hash and metrics.
The loader checks the CSV hash, schema and summary, not cryptographic authenticity.
This checkpoint intentionally accepts only the fixed 120-lead experiment; it is
not a general-purpose Lead importer. Browser and natural-language integration
are still pending. Do not add or convert more leads before this test.

## Combined browser workspace (stage 4)

Operator confirmed the live capture reconciled exactly: 120/45/30, 37.50% and
25.00%, country counts all matching. The optional --lead-snapshot argument
loads the integrity-checked lead experiment independently of the opportunity
snapshot. Dates are displayed separately; no cross-dataset joins are performed.
Structured lead queries support count, conversion, lead-to-opportunity, country,
source, owner ID, all/this/last creation month and one breakdown dimension.
Local AI lead questions use a separate constrained schema with a review-before-
calculation proposal. The original opportunity benchmark prompt/schema remain
unchanged. Lead AI routing is experimental; domain detection is lexical, not a
complete intent classifier. Named owners, conversion-event dates, arbitrary
dates, cross-domain calculations and paid-provider lead routing are not supported.
The source vocabulary for local AI is the three synthetic seed sources; structured
filters reflect the actual snapshot. No financial result is shown until approval
except predefined questions or explicit structured queries. No new CRM writes.

## Live browser smoke test and date-scope regression

All ten predefined browser queries returned OK. The operator then tested six
new questions. Three local Lead proposals incorrectly added this_month despite
no requested date: Saudi conversion, conversion grouped by country, UAE linked
rate. The Saudi proposal was confirmed and returned 60%, coincidentally equal
to the all-time cohort because the seed was created in one month. Qatar count
and Saudi open pipeline proposals were correctly scoped but not confirmed in
the submitted output. Future conversion prediction was declined.

The revised Lead planner instructions explicitly require all creation dates
when no date is requested. A deterministic lexical date-scope gate rejects
invented or missing supported date filters; explicit month cohorts require
creation wording. Ambiguous month and unsupported time references are declined,
not silently rewritten. Regression tests use a two-month fixture where all-time
conversion is 50%, this month 100%, previous month 0%. Tests use mocked model
plans, not independent model evaluation. The gate is conservative and incomplete;
other semantic errors and false refusals remain possible. Review-before-calculation
remains mandatory for model proposals. Original opportunity routing is unchanged.

## Retest and reusable comparisons

The five targeted live retests all returned correctly scoped proposals and confirmed
calculations. November had no leads, so the conversion percentage was unavailable.
The date-gate commit passed CI. This is not broad model accuracy evidence.

The browser now provides a structured Compare groups panel. It uses the same
validated deterministic query functions, with a single selected metric and disjoint
group values from the loaded snapshot. Supports pipeline, weighted pipeline,
lead count, conversion and lead-to-opportunity. Comparisons report each group,
its complete metrics, difference from the first group, and tagged record evidence.
Rate differences are calculated from displayed two-decimal rates (percentage
points). Missing metrics are unavailable, not zero. UI supports two groups and
all captured dates; the bounded backend accepts 2–8 groups and validated common
filters. No new natural-language comparison routing, cross-domain joins, or
contextual memory yet. This separates calculation validation from AI interpretation.

## Natural-language country comparisons

Operator's structured Saudi/UAE comparison returned 60% vs 45%, -15 percentage
points relative to Saudi, 40 evidence records. The structured comparison commit
passed CI. Local AI now has a separate bounded comparison planner for explicitly
named GCC countries, one metric, all captured dates, no additional filters.
The model must preserve the country list and order exactly. Known unsupported
scopes and explicit metric mismatches are declined; the user must approve the
full proposed scope before the same structured engine runs. This is not a full
semantic parser; unrecognized conditions or wrong metric interpretations remain
possible. Structured comparison still supports additional dimensions and backend
common filters. Existing opportunity benchmark schema remains unchanged. No
conversational follow-ups, multi-metric plans or cross-snapshot joins yet.
