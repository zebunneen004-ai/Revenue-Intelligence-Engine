# Multi-query analyst (experimental)

The separate Plan multiple metrics button uses a bounded local model schema
to propose 2–4 independent queries. The normal Ask route now automatically selects multi-query planning when two
or more explicitly recognized metrics are detected. The manual button remains
available for experimental paraphrases. No recognized multi-query request
falls back to a partial single-operation result.
Each metric and filter is validated, explicit country/category anchors checked,
and the entire plan reviewed before execution. No free-form code, joins,
derived ratios, rankings or historical model planning. Opportunity date scopes
in natural-language multi-plans are not yet supported. Lead date scopes are
limited to existing explicit creation cohorts. Each result displays its own
snapshot, metrics, evidence and limitations; results are never summed.
The static schema is sent to Ollama, not captured records or identifiers.
The user must check all operations and filters; model interpretation is not
proven correct by schema validation. Automated tests use mocked transport;
unseen-question and local model browser testing remain pending. This is a
first compositional planning increment, not a general agent or final release.

Operator results at b9a5e14 went through the single-query path: the Saudi
open/weighted request returned open pipeline only, lead count/conversion and
the mixed dataset request declined, and meeting-to-won declined correctly.
This checkpoint adds automatic routing for recognized explicit metric anchors,
checks requested metric coverage, and rejects inconsistent common-country or
forecast-category filters rather than guessing. These conservative checks
may reject legitimate requests with different per-operation scopes.
Unrecognized phrasing and filter assignment remain limitations; the model
still needs review. Live local-model planning has not yet been validated.

Live results at 6037003: Saudi open and weighted pipeline succeeded (USD
3,404,500 and USD 1,520,350; 40 evidence rows each). Lead count/conversion
and combined opportunity/lead requests failed with generic validation.
Meeting-to-won correctly declined. The exact cause of the failed model
responses was not captured. This increment narrows the model schema to
explicit metrics, permits null optional fields (discarded only at model
proposal parsing), and distinguishes transport/response failures from
invalid query contracts without exposing raw model output. Actual non-null
wrong-domain filters still fail closed. Tests now use real Analyst and
LeadAnalyst objects for lead-only and mixed results with different dates.
Live model retest remains required.

Live operator retest at 9942563: four of five supported requests succeeded
(lead totals, mixed unfiltered totals, Saudi lead rates, Saudi open/weighted
pipeline). UAE weighted pipeline plus lead conversion returned query_contract;
the precise rejected model output was not retained. This increment simplifies
the model vocabulary to a shared country dimension and compiles it into
market or lead_country according to metric. Existing structured queries retain
their strict dataset-specific fields. Conflicting non-null fields are rejected.
Lead-only plan headers use lead capture dates; mixed headers display both
dates rather than implying a shared capture. Plan review uses readable filter
tables instead of raw JSON. No joins or new calculations are enabled.
Live retest of mixed filtered requests remains pending.

Operator retest at 7996a6e: all four requested plans succeeded, including
mixed UAE and Saudi country scopes, lead-only and mixed headers. Eight
distinct metric values matched prior reference calculations. This is a
small live acceptance round, not a general model accuracy estimate.
