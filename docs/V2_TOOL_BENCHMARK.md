# Local AI tool selection benchmark

Run the module revenue_engine.tool_benchmark with an existing advanced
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

## First live development baseline (1e95b98)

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
