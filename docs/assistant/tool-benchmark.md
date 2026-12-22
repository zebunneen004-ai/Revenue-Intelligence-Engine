# Local AI tool selection benchmark

Run the module revenue_engine.assistant.tool_benchmark with an existing advanced
opportunity snapshot, --lead-snapshot, --model and --output. It uses the same
proposal path as the experimental button. It validates all reference scopes
before running, checks the local model endpoint, prints one outcome per case
and saves a new local JSON report with questions, reference plans, proposed
plans, elapsed seconds and model call counts. Keep the report under ignored
build/; do not commit captured data or credentials. The questions and plans
contain only fixed synthetic benchmark vocabulary.

Twenty supported compound questions and twelve unsupported questions form
a frozen development baseline. Some cases revisit earlier acceptance tests;
most use different formulations or combinations. A correct plan matches
the manually authored tool, metric, filter, direction and comparison order
exactly, ignoring only the order of independent operations. Valid but
incorrect plans count as wrong, even if numeric answers happen to coincide.
A supported decline is a failure for coverage, not a correct answer.
Unsupported proposals count as unsafe acceptance for this benchmark even
though they still require approval and the tools themselves are read-only.
Transport errors are separate, not successes. Guard declines can occur
without a model call; report both supported and unsupported denominators.
This benchmark never confirms a plan or calculates commercial values.
Numerical validation is covered by separate deterministic tests.
This public set is not held-out and does not establish general accuracy;
reserve a separate unseen set for final release evaluation. Do not tune
individual questions into hardcoded answers. Compare models on identical
cases, snapshots and settings before selecting a recommended model.

The local model is not invoked by GitHub tests. Mocked tests exercise
the scorer and benchmark runner; actual model quality is measured locally.

## First live development baseline (50a2efa)

Qwen3:4b, opportunity capture 2026-12-07 and lead capture 2026-12-06:
17/20 exact supported plans (85%), 12/12 unsupported declines, two supported
declines and one incorrect accepted plan. Overall 29/32 (90.625%). All 12
unsupported cases were intercepted without invoking the model. Supported
cases took 195.061 seconds in aggregate (mean 9.753, median 9.4845 seconds).
The wrong plan S18 applied Bahrain to both lead count and conversion, instead
of the reference global count and Bahrain conversion. The wording can be
interpreted differently by a human; retain the original benchmark without
changing the reference. S01/S20 were declined after one model call; raw
proposal and exact rejection reason were not retained, so causes are unknown.

Scope-diagnostics revision: prompt clarifies independent country assignment,
explicit overall totals, repeated country qualifiers and comparison operands.
A conservative directly-modified overall metric guard declines conflicting
proposals rather than guessing or silently correcting them. It is not a
complete semantic validator. Reports now record parsed local model proposals
(including rejected ones), categorical diagnostic codes, planner revision and
schema/prompt hash. This is for fixed synthetic local benchmark questions only;
keep reports under build/ and do not upload arbitrary business questions or
model output to the public repository. Existing 32 cases and scoring remain
unchanged. New live scores and stronger-model comparisons are pending.

## Scope-diagnostics-v2 operator results (741f39b)

On the same 32 development cases and reported capture dates, Qwen3:4b produced
16/20 correct supported plans, four supported declines (S09, S14, S18, S20),
zero wrong plans and 12/12 policy declines. Qwen3:4b-instruct produced 16/20,
three supported declines (S15, S18, S20), one wrong plan (S05) and 12/12 policy
declines. Both overall scores were 28/32. These are operator-reported local
runs with identical planner prompt/schema hash; no raw snapshot data committed.
The instruction-only wrong plan ranked a requested scalar total. Other failures
were invalid comparison/ranking arguments or incorrectly narrowed global scope.

## Bounded replan revision

Keep the original tool schema and initial prompt. For a recognized plan-contract
or semantic rejection, permit exactly one additional model call with a fixed
diagnostic instruction, then apply the same full precheck and validations.
No retry for policy declines, explicit model declines or transport failures.
No auto-execution. A conservative additional check covers explicit independent
clauses separated by plus, alongside, together with, as well as or semicolons:
one recognized metric with unambiguous operation/country anchors. This does not
prove natural-language intent for arbitrary wording or shared scopes. The
benchmark preserves both model proposals, initial rejection code, model call
count and total latency. Existing 32 reference cases are unchanged. Prompt hash
includes correction instructions. Mocked regression tests exercise both repair
and persistent rejection; new live results and unseen-set evaluation pending.

## Bounded-replan-v3 operator result (d4bf646)

Qwen3:4b, unchanged captures and frozen development cases, planner hash
8fff0cb9a3ee5e6cea37850bd4434530435e7764223b971d482ba8e8bc7fa321:
19/20 supported exact plans, one supported decline (S18), zero wrong plans,
12/12 unsupported declines. Overall 31/32 (96.875%). Supported latency based
on printed rounded per-case times: 278.86 seconds total, 13.94 seconds mean,
10.075 seconds median. Compared with v2, supported accuracy increased by
15 percentage points, while retries increase latency. One run is not a
statistical guarantee. CI at d4bf646: 332 passed, V1 release audit successful.
S18 remains ambiguous under some readings; retain the reference unchanged
and do not optimize the planner solely for that case.

## Fresh transfer evaluation

The optional --suite transfer selects a separate, author-designed set of 20
supported and 12 out-of-scope compound requests. It is frozen before any live
results; the planner is unchanged from d4bf646. Cases probe mixed directions,
repeated metrics, independent scopes, differing operand order, shared scopes,
unsupported dimensions, dependencies, unfamiliar geography and missing filters.
Reference plans are not given to the model. This is a fresh transfer check,
not a third-party independently authored or secret held-out test. Report
results separately; do not pool with or overwrite the development benchmark.
Both suites retain per-case diagnostics and a case-set hash. Some unsupported
requests may expose incomplete lexical policy; any accepted out-of-scope
plan is a failure, even though it still requires human confirmation. The
same captured opportunity and lead inputs should be used. No calculations
are executed in this benchmark. Live transfer performance is pending.

## First fresh transfer result (327521a)

Operator-reported Qwen3:4b result on transfer-v1: 17/20 supported exact
plans, 3 supported declines, 8/12 correct unsupported declines and 4
unsupported proposals (25/32 overall). No business calculations ran.
All three supported declines had correct final model proposals: T05
mixed directions, T08 comparison mention-order language, T11 two
comparisons with different operand order. Whole-question validation
incorrectly overrode the locally correct scopes. Four out-of-scope
requests were accepted after silently dropping exclusion, numerical
threshold, arithmetic or dependent-operation requirements (X03, X07,
X08, X12). No change to original scores or reference cases.

## Operation-scopes-v4

Keep the schema, model prompt and bounded correction mechanism unchanged.
Check directions and comparison operands per independently delimited,
single-metric clause; only fall back to whole-question ordering for
unbound operations. Distinguish mention-order language from ranking.
Add conservative policy checks for recognizable exclusions, numerical
conditions, unsupported dimensions, arithmetic and dependencies before
model invocation. These capabilities are not implemented by this planner;
the guard cannot prove that arbitrary paraphrases are supported. Tests
exercise analogous positive and negative cases without embedding benchmark
answers in application logic. The transfer suite is now a development
regression suite, not unseen evidence for this revision. Retest both
frozen suites; a later independent evaluation remains required. No claims
of improved live performance until measured.

## Operation-scopes-v4 transfer regression (b2cb695)

Operator-reported Qwen3:4b run: all 20 supported plans correct and all 12
unsupported requests declined, 32/32 overall. Same transfer case hash
0dfa626693de1c51a777e36f6623d053f928b32a9e8bfa1defdcadce6d23e804,
same captures and planner prompt/schema hash as the first transfer run.
This is a regression result after examining failures, not an unseen
accuracy estimate. X02 and X04 required model calls; the other ten
unsupported requests were declined without model calls. GitHub CI:
346 tests passed, V1 release audit successful. Development suite retest
and further unseen evaluation remain outstanding.

## Advanced structured opportunity filters

The deterministic open/weighted pipeline query contract now supports a
paired probability_operator (gt/gte/lt/lte/eq) and probability_threshold
(decimal string 0–100, up to six decimal places), plus next_step
(present/missing). Existing date, market, forecast and other filters
combine with AND. The browser's structured query form exposes these
controls; evidence includes the underlying probability or next-step
presence. Any unknown probability in the otherwise matching population
makes an exact threshold total unavailable rather than reporting a
partial total. Next-step presence is not a measure of activity or quality.
No change to the natural-language model schemas or the tool planner's
limited scope; historical benchmark cases remain defined for that planner.
No new Salesforce capture, CRM writes or external data processing.
Automated and operator browser validation pending at implementation.

## Structured advanced filter live acceptance (367cfad)

GitHub CI: 370 tests passed, V1 release audit passed. Operator browser
tests and a separate CSV/advanced_fields JSON Decimal calculation on
the December 7 synthetic opportunity capture reconciled exactly:
170 open / USD 14,639,500; weighted USD 6,889,375; probability >80%
31 / USD 2,366,500; probability <50% and next step present 21 /
USD 1,492,500 open and USD 194,400 weighted; probability >=50% and
next step present 46 / USD 2,768,825 weighted; all recorded next
steps 67 / USD 2,963,225 weighted. No source rows committed.
These are checks on saved synthetic data, not production validation.

## Advanced scalar natural-language route

Normal Ask recognizes an explicit pipeline metric plus numerical
probability or next-step scope before other routing paths. A dedicated
local schema supports a single open/weighted pipeline total, optional
billing country and forecast category, one numerical probability
comparison and/or next-step presence. An independent conservative
scope recognizer checks all recognized filters and rejects residual
unrepresented wording; the model proposal must agree exactly before
human confirmation. No calculation at proposal time. No fallback to
cloud or to an unfiltered query. Date periods, additional constraints,
multiple metrics, ranges and dependent calculations remain outside
this natural-language route. Structured filters still support date
periods. This deliberately bounded recognizer is not unrestricted
language understanding; no new live model results claimed. The
experimental compound tool planner and frozen benchmarks are unchanged.

## Advanced scalar first live run (165c2e1)

CI: 392 tests passed, V1 release audit successful. Operator browser
acceptance on the same synthetic capture: 2/3 correct proposed scopes,
one model-stage decline for open pipeline probability >80%. The old
generic failure message does not identify the exact model failure.
Weighted probability >=50% with a recorded next step reconciled to
46 opportunities / USD 2,768,825. Saudi Arabia weighted probability
>=65% with a recorded next step returned 6 / USD 462,600; independent
row-level monetary reconciliation pending. The numerical engine had
already independently reconciled the >80% total, so this is not evidence
of a calculation defect.

Allow one bounded model correction for a declined, malformed or mismatched
advanced scalar proposal, using categorical feedback only. Validate the
same independently recognized scope again, require explicit confirmation,
and do not retry a transport/response failure. Record attempt count and
categorical diagnostic in the response; no raw model payload or data is
logged. The existing scope recognizer and structured query calculation
are unchanged. New live results and CI verification pending.

## Advanced scalar live regression (2bb26f6)

397 CI tests passed, V1 audit passed. Three operator browser tests all
returned correct reviewed scopes: open probability >80% 31 / USD
2,366,500 (previously independently reconciled); Qatar open probability
<35% 6 / USD 545,000; weighted missing next step 103 / USD 3,926,150
(reconciles by subtraction from independently checked complementary
totals). Qatar and earlier Saudi Arabia 6 / USD 462,600 still require
direct raw-record checks. No attempt counts were supplied for the live
browser tests; cannot claim that the successful retry specifically
caused the recovery.

## Derived structured metrics

Separate read-only endpoint and browser panel for average open deal
value, open pipeline per captured lead and weighted pipeline per
captured lead, overall or an observed country. Numerator and
denominator are existing validated aggregates; no record-level join.
Cross-dataset country scopes require the country observed in both
datasets. Both capture dates are shown. Ratios are descriptive, not
revenue attribution, and use all captured dates; missing numerator or
zero denominator produces unavailable. Rounded half up from reported
minor-unit numerator. Evidence is tagged by source and date. No AI
routing changes; structured capability must be independently checked
before natural-language integration. CI/live validation pending.

## Derived metric first browser acceptance (48b8f4f)

Operator browser results on the existing synthetic captures: average
open deal USD 86,114.71 (170 opportunities), open pipeline per captured
lead USD 121,995.83 and weighted pipeline per captured lead USD 57,411.46
(170 opportunities and 120 leads; 290 evidence entries each).
All three match arithmetic on the previously reconciled overall aggregates.
UAE average USD 77,888.89 / 18 opportunities was also observed, but its
underlying country total is not yet independently reconciled. Saudi Arabia
per-lead acceptance remains outstanding.

CI at 48b8f4f: 401 passed, four failures in existing lead workspace,
comparison and context page tests because the new panel assumed a
market contract existed on the opportunity fixture. The correction
suppresses derived configuration where the opportunity query contract is
absent and hides the empty panel; it also corrects the displayed singular
unit from "opportunitie" to "opportunity". No formula changes. Prior failed
CI is retained as evidence; new CI verification pending.

## Country-level numerical reconciliation (22ba3ef)

CI repair confirmed: 406 tests passed, V1 release audit successful.
Operator independent CSV/JSON arithmetic confirmed UAE open 18 /
USD 1,402,000 / average USD 77,888.89; Qatar probability <35% 6 /
USD 545,000; Saudi Arabia probability >=65% with next step present
6 / USD 462,600 weighted. Saudi Arabia reference derived ratio:
USD 1,520,350 weighted / 20 captured leads = USD 76,017.50.
The latter is an independent reference, not yet a browser acceptance.

## Derived scalar natural-language planning

Normal Ask now routes recognized derived expressions to a separate local
schema, with exact agreement against an independently recognized metric
and country and one bounded correction for a rejected proposal. The
browser discloses formula, country, and source dates before confirmation.
No calculations during proposal. The structured endpoint remains the
execution path. Unknown scope and extra filters, date restrictions,
rankings, comparisons and dependencies are declined rather than partly
answered. This bounded vocabulary is not arbitrary arithmetic or
unrestricted natural-language understanding. No change to the compound
planner or its benchmarks. Live tests and CI pending.

## Derived natural-language live acceptance (b8d4bbf)

CI: 423 tests passed, V1 release audit successful. All three reviewed
browser queries matched independently established references: Saudi
weighted pipeline per captured lead USD 76,017.50 (40 opportunity and
20 lead evidence entries); UAE average open deal USD 77,888.89 (18
opportunities); overall open pipeline per captured lead USD 121,995.83
(170 opportunities and 120 leads). These are bounded synthetic
acceptance checks, not an unseen accuracy estimate.

## Dependent structured country analysis

New explicit read-only structured operation selects the unique first
country by ascending or descending ranking of one of the five existing
scalar metrics, then calculates a different metric for that country.
All captured dates, separate source dates, existing ranking evidence
and target evidence retained as two child results. A tie, unavailable
ranking value or unobserved target country blocks the target calculation;
a missing target value is unavailable rather than zero. The observed
country universe is determined by the selection dataset, not silently
intersected with the target dataset. No AI routing, derived-ratio
ranking, arbitrary multi-step graphs, date scopes or record changes.
Browser controls and automated test cases added; CI/live validation
pending.

## Dependent structured browser acceptance (002ba22)

CI: 433 tests passed, V1 audit successful. Operator ran three valid
combinations (different from the initial suggested tests): highest open
pipeline -> Kuwait USD 3,932,500 -> weighted USD 1,841,400 (40 deals);
highest weighted -> Kuwait -> open USD 3,932,500; lowest weighted ->
Qatar USD 676,900 (16 deals) -> lead conversion 8/20 = 40%.
All six reported country open and weighted totals add to the previously
independently reconciled portfolio totals, USD 14,639,500 and
USD 6,889,375 respectively, with 170 open records. Individual country
ranking reconstruction from raw CSV/JSON and reverse cross-dataset
selection acceptance remain pending.

## Dependent natural-language planning

Normal Ask recognizes bounded two-step country dependencies. The local
model proposes a selector metric, direction and target metric; a
full-match grammar independently checks explicitly bound scopes.
A correction attempt is permitted but execution requires exact agreement
and confirmation. The preview displays the observed country universe and
both source dates without selecting a country or calculating values.
The existing structured dependency executor is unchanged. This is
not a general graph planner: filters, derived ratios, more steps,
ambiguous target binding and unsupported phrasing remain outside
the route. Experimental compound planner and its benchmarks remain
unchanged. Live and CI validation pending.

## Dependent natural-language acceptance (a716dbc)

CI: 446 tests passed, V1 release audit passed. All three reviewed
operator queries preserved the dependency: highest weighted -> Kuwait
USD 1,841,400 -> lead conversion 7/20 = 35%; lowest conversion -> Oman
4/20 = 20% -> weighted USD 1,425,175; lowest open -> Qatar USD 1,392,500
-> 20 leads. Lead country counts reconcile to 120 and conversion
counts to 45. Individual group totals still require independent raw
record verification; these are synthetic browser acceptance checks.

## Consolidated Sales Overview prototype

New local CLI produces Markdown and full JSON query evidence in a new
operator-selected directory. Uses existing verified current opportunity
capture, optional comparable earlier opportunity capture and optional
lead capture. Includes executive KPIs, remaining-month/next-90-day
Commit and Best Case, overdue and near-term pipeline, country/owner
breakdowns, lead conversion, historical endpoint movement and review
change where available. Missing activity, opportunity creation, sales
targets, booked revenue, employer scope and stage history explicitly
unavailable. All captured open types, not company New Business. No AI
or network calls, no CRM changes. Scope dates and rounding limitations
disclosed. Automated and operator acceptance pending.

## Sales Overview first operator acceptance (464642e)

CI: 450 tests passed, V1 audit successful. Operator generated Markdown
and JSON successfully from Dec 7 opportunity / Dec 6 lead captures and
Dec 2 comparison. Report reproduces established overall metrics,
remaining month and overdue figures, forecast categories, six countries,
and lead totals. Next 90 days open USD 11,098,500 (123); missing next step
USD 9,152,000 (103); high-priority review increased USD 138,500 with
unchanged overall open pipeline. All opportunities share one owner ID,
so no meaningful representative comparison. Output now includes
fixed-month Commit/Best Case bridge and observed slips/closure counts.
A separate standard-library audit independently reconstructs current
aggregate fields from manifest-checked CSV/JSON records; it does not
audit historical movement, narrative, or per-record evidence. New
workflow and live independent audit pending.

## Independent current-aggregate acceptance (16b69ad)

CI: 451 tests passed and V1 release audit passed. Operator ran the
independent audit of v1 report JSON from the existing synthetic
captures: 40/40 aggregate checks passed, including all country and
owner groups and lead conversion metrics. No discrepancies. This
closes independent verification of the country-ranking aggregate inputs,
not source authenticity or unrestricted model accuracy.

Extended optional historical audit reconstructs endpoint bridge and
movement evidence, close-date pushes, observed closures, fixed-month
forecast aggregate and evidence values, and high-priority population
aggregates from two manifest-checked captures. Requires explicit
comparable-capture confirmation. Narrative, current query evidence,
historical review flags per record and forecast reason classifications
remain outside scope. The regenerated v2 report is required for fixed
month fields; v1 current-only audit remains compatible. CI and live
historical acceptance pending.

## Extended Sales Overview acceptance (86bed9b)

CI: 452 passed and V1 release audit passed. Operator regenerated the
v2 report and obtained 56/56 independent checks (40 current aggregate
and 16 historical). No discrepancy reported. The fixed December
Commit/Best Case balance was USD 300,500 at both endpoints; net pipeline
movement was zero; high-priority review increased USD 138,500 across
three additional opportunities. Narrative, current query evidence,
per-record historical review flags and forecast reason classifications
remain outside the independent audit scope.

## Weekly activity intelligence prototype

Separate fictional multi-representative event ledger, not Salesforce
data and not merged with the existing capture. CLI also accepts an
explicitly operator-supplied synthetic normalized CSV. Inclusive
seven-day windows, comparison with preceding seven days, held meetings,
no-shows, cancellations, sent proposals and started trials by event
owner. Linked meeting cohort conversion counts distinct held meetings
with an explicitly linked sent proposal observed through the disclosed
observation date, attributed to meeting owner. Proposals sent during a
week are not necessarily linked to that week's meetings; unequal
follow-up time is disclosed. Invalid identities, outcomes, links,
future events and partial windows rejected. No writes to CRM and no
network calls. Activity data capture, opportunity joins and integration
with the Sales Overview remain pending. New CI/live validation pending.

## Activity demonstration acceptance (6126e74)

CI: 462 tests passed and V1 release audit passed. Operator executed the
fictional activity report, current Dec 7–13 versus Nov 30–Dec 6,
observed through Dec 14. Counts: held 5 vs 3, no-show 1 vs 3,
cancelled 1 vs 0, proposals 5 vs 1, trials 1 vs 0. No-show 1/6 =
16.67%, linked meeting cohort 3/5 = 60%. Three fictional reps reconcile.
The demonstration is not a Salesforce activity capture.

## Activity metadata preflight

New read-only Developer Edition CLI checks Task, Event and Opportunity
describes individually using the existing local OAuth transport.
Explicit personal-dev confirmation required. Unknown or enabled write
permissions block candidate-field output, as does non-queryability.
Only candidate field API names and limited metadata are printed; no
record query, picklist values, credentials or local snapshot writes.
The preflight does not establish field-level query access or outcome
semantics. Activity ingestion requires confirmed mappings and a
synthetic record scope. Opportunity CreatedDate visibility is a
precursor to creation-cohort analytics, not historical creation value.
CI and operator preflight pending.

## Metadata preflight operator acceptance (a97a49e)

CI: 466 passed and V1 audit passed. Operator authenticated successfully
to the isolated personal Developer Edition. Opportunity describe was
queryable and all three object write flags false, with all candidate
fields visible including filterable CreatedDate. Task and Event describe
unavailable; cause not established. No activity records captured.
Do not broaden integration write permissions or infer activity outcomes.

## Creation cohort capture

Separate read-only synthetic Opportunity capture using Name prefix and
all statuses, validated creation timestamps, currency and record IDs.
Reports two complete Monday–Sunday GST creation cohorts and the
current week-to-date, with owner/type group reconciliation and evidence
IDs. Current amounts, ownership and status are observed at capture,
not original amounts, original owners or closure events. This is not
a historical gross created-pipeline measure. Existing captures and
reports are untouched. CLI saves locally with manifest and CSV hash;
no Salesforce writes. CI and live capture pending.

## Creation capture and activity access acceptance (1ebf61a)

CI: 477 passed; V1 release audit passed. Dec 15 GST capture contained
242 visible synthetic opportunities, all created Nov 30–Dec 6, USD
21,898,500 current total amount; 170 open (USD 14,639,500), 48 won,
24 lost. Subsequent complete week and current partial week had zero
visible creations. Open totals agree with the earlier capture; this
does not establish independent row identity or historical creation value.

Operator enabled Access Activities on the existing read-only permission
set. Task and Event describes became queryable with createable,
updateable and deletable all false; Opportunity remained read-only.
No Task/Event record query was run. Type and WhoId/WhatId were not
visible, and no explicit attendance/outcome field was observed.

## Synthetic Salesforce activity capture contract

New module queries Task and Event only after both read-only metadata
checks pass. Restricted to Subject prefix SYN - ACTIVITY - . Controlled
fixture subjects encode explicit meeting outcomes and proposal/trial
links (not a production classifier). Example Event: SYN - ACTIVITY -
MEETING M1 HELD. Example Task: SYN - ACTIVITY - PROPOSAL P1 LINK M1.
Meeting dates use StartDateTime in GST; completion dates use
CompletedDateTime, with explicitly Completed status and IsClosed true.
Links must identify a held Event and follow its end timestamp.
No fallback to calendar attendance or creation date. Unique keys and
record IDs, evidence and hashes retained locally. Counts by complete
weeks and current partial week, with no-show and linked cohort rates.
Empty visibility and malformed or incomplete fixtures fail closed.
No CRM writes, no permissions changes by the module. CI/live pending.

## Live synthetic activity acceptance (26adf59)

GitHub CI: 488 tests passed and V1 release audit successful.
Operator created one explicitly labelled held Event and one completed
linked proposal Task in the isolated Developer Edition. The initial API
capture returned no visible synthetic activity records despite read-only
object access. Administrator queries established that both records had
no related Account or Opportunity; the Event was not private and the
Task had a valid completion timestamp. The administrator associated
both existing activities with the previously visible synthetic Account.
The same restricted integration then captured both successfully, without
a code change or expanded integration permissions.

Operator report as of Dec 15 GST: one held meeting, one linked proposal,
zero no-shows, cancellations and trials; 0% no-show rate and 100% linked
meeting conversion (1/1). Both records fall in the current partial week.
Earlier complete weeks have zero observed events and unavailable rates.
Capture and evidence saved locally; no raw records committed. These are
two controlled fictional records, not evidence of general accuracy or
production activity semantics. Multi-outcome live acceptance, independent
activity audit, and consolidated report integration remain pending.

Future historical movement scope: evaluate field-history reconstruction,
owner transfers, forecast/date changes, and product-grain reconciliation
with explicit history coverage and independent tests. Any external code
reuse requires documented permission covering public redistribution and
appropriate attribution; do not assume that a shared archive is licensed.

## Expanded live activity acceptance (operator result)

Seven visible synthetic CRM activities: four Events, three completed
Tasks. Two held meetings, one no-show, one cancellation, two proposals
both explicitly linked to the same held meeting, and one trial linked
to the other held meeting. Capture Dec 15 GST: no-show rate 1/3 =
33.33%, distinct held meeting-to-proposal conversion 1/2 = 50%.
All figures matched the predeclared expectations. Earlier complete
weeks have no visible events and undefined rates. Single-owner capture;
not evidence of multi-owner live reporting or actual commercial outcomes.

## Independent local activity audit

New standard-library module independently reconstructs normalized event
rows from saved source evidence, checks hashes and manifest counts,
and recalculates all four reporting windows, owner totals, rates and
evidence identities. No dependency on the production calculation or
normalization functions, no Salesforce or model calls. Tests include
altered output and inconsistent source/CSV evidence. The audit cannot
prove source authenticity, permissions beyond recorded flags, completeness
of visible data, the original IsClosed flag (not saved in v1 evidence),
or correctness of the Markdown narrative. CI and local acceptance pending.
Run python -m revenue_engine.salesforce_activity_audit <capture-folder>.

## Activity audit acceptance and creation-cohort independent audit

Activity audit commit 110f3f6: GitHub push workflow 49515092748 completed
successfully. Operator ran the independent auditor on the seven-record
live synthetic capture: 26/26 checks passed, including all four windows,
owner membership, rates, evidence, manifest and normalized CSV.

New creation audit independently validates the saved normalized CSV
against its manifest and recalculates all-visible metrics, three windows,
owner and opportunity-type groups, evidence and complete-week deltas.
It does not import the cohort analyzer. It cannot establish raw CRM
authenticity, visibility coverage or creation-time amounts; only the
normalized records were persisted by the original capture. Eight new
tests include mismatched report, hash and future-date cases. New CI and
local acceptance pending. Run python -m revenue_engine.salesforce_creation_audit <capture-folder>.

## Creation audit acceptance and consolidated overview

Creation audit commit 72e3c14: push workflow 49516433706 completed
successfully. Operator ran saved capture-v1 auditor: 26/26 checks
passed. Total local report audit checks across previous Sales Overview
(56), activity (26), creation (26): 108; differing datasets and dates.

Sales Overview now supports optional --activity-capture and
--creation-capture directories, each independently audited before
attachment. --confirm-same-dev-org is required: manifests do not prove
common organization identity. Supplemental JSON reports, manifests and
hashes are embedded; underlying original files remain local. Currency
must match. Dates remain independent and no cross-date causal or
same-snapshot reconciliation is asserted. Schema v2 only when a
supplement is included; legacy v1 remains unchanged. Creation amounts
remain current-at-capture, not original gross new pipeline. Activity
outcomes remain explicit synthetic labels. The overview auditor
requires original supplemental folders, reruns source audits and
compares embedded packets exactly. It does not independently validate
narrative or source authenticity/completeness. [CI passed for 0828e89](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/actions/runs/49518719951).
Combined acceptance on the original local captures remains pending.
