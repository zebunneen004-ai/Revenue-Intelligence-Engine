# Local AI evaluation — initial development benchmark

The fixed 200-case suite includes 8 deterministic exact phrases, 144 supported
model questions (24 templates across six billing countries), and 48 unsupported
model questions (including write and instruction-override requests). These are
correlated template families, not 200 independent examples or a blinded holdout.
Do not tune and report this suite as independent validation.

Use the existing verified advanced synthetic snapshot and a locally running
Ollama instance with cloud features disabled. From repo root:

```powershell
$env:PYTHONPATH = "src"
py -3 -m revenue_engine.assistant.ai_benchmark "build/salesforce_snapshots/<capture>" --model qwen3:4b --suite smoke
```

The 12-case smoke suite includes 2 exact, 6 supported AI and 4 unsupported AI
questions. The full suite is opt-in with --suite full. Each result is saved
in ignored build/ai_benchmarks, including expected and actual scope, outcome
and wall latency. A nonzero exit means at least one failure (or interruption);
partial results are preserved after Ctrl+C. No raw model output, financial
evidence rows, credentials or paid API are required. Use fictional data only.
Execution errors are not counted as successful refusals. Expected result
comparison uses the same deterministic structured engine; separate evidence
arithmetic checks counts and sums (including weighted totals) but is not
independent source reconciliation. Duplicate-screen evidence is compared to
the deterministic engine only. Latency includes cold load if applicable.
Future independent held-out questions, repeated cold/warm tests, and source
reconciliation are required before production claims.

## Intent policy revision (v1)

The first live 12-case run on Qwen3 4B returned 9/12 passes, including 6/6
supported model questions but only 1/4 unsupported questions. Two inappropriate
read answers and one execution error were observed; no write functionality
was available. Supported median wall latency was 7.17825 seconds.

A conservative deterministic intent precheck now declines recognized write,
unsupported revenue/activity/ranking/comparison, multi-market/multi-category,
and instruction-override requests before either model provider is called.
Explicit supported market and forecast category anchors are also checked
after routing, before the calculator runs. These lexical checks are not a
complete semantic classifier or security boundary, may over-refuse, and do
not guarantee prompt-injection resistance. The tool allowlist and lack of CRM
write endpoints remain the actual capability boundary.

Benchmark summaries now separate end-to-end pass rates from model-only
subsets, routing paths and attempted model calls. A precheck refusal is an
application pass, not evidence of model accuracy; a postcheck is also a
policy intervention. Rerunning the same smoke cases is regression testing
after inspecting failures, not independent validation. Use fresh unseen
questions before making generalization claims.


## Fresh challenge suite (frozen after policy v1)

User-observed regression results on the saved synthetic Salesforce snapshot:
12/12 passed; six model calls passed, two exact questions passed, four policy
prechecks declined unsupported requests. No model-only unsupported cases
were attempted, so its refusal rate is not estimated by that run. Median
supported latency was 8.95545 seconds (previous run 7.17825 seconds);
no speed improvement established.

The separate 32-case challenge suite adds 16 individually written supported
questions and 16 unsupported requests covering excluded filters, ratios,
unsupported dimensions, grouping, date ranges, history, context, writes
and injection. Run with --suite challenge. The existing 200-case corpus and
12-case regression subset remain unchanged. No policy or model changes are
included in this checkpoint. Labels are based on the current supported
scope, not on observed responses. This is a fresh development challenge,
authored with knowledge of the architecture, not a blinded independent
holdout. Preserve its first-run output before tuning.


## First fresh challenge results and revised product boundary

User-reported first run: 19/32 passed (59.375%), 13/16 supported (81.25%),
6/16 unsupported (37.5%), 2 wrong scopes, 3 execution errors, 8 inappropriate
answers. Supported median 7.6943 s, maximum 23.4372 s. All 32 attempted model
routing. These are descriptive results on one synthetic development snapshot.
The earlier 12/12 regression result did not generalize. No evidence of CRM
writes or fabricated arithmetic; the issue is intent and missing constraints.

The browser now requires explicit review and structured submission before
calculating non-predefined AI suggestions. The existing benchmark deliberately
retains automatic execution on synthetic data only so its scores remain
comparable and do not count human confirmation as model accuracy. Human review
is a usability and error-control measure, not a security authorization mechanism
or evidence that the model has improved. Future evaluation should measure
proposal correctness, reviewer comprehension, review time, and residual errors.

## Model comparison checkpoint

The browser proposal and rejection workflows were live-tested by the operator
with the Saudi Arabia synthetic open-pipeline question. The approved result
matched the prior independent CSV reconciliation. Rejection displayed the
no-calculation message. These observations are not a general safety guarantee.

Compare qwen3:4b-instruct against the existing qwen3:4b challenge run using the
same snapshot, 32 cases, schema and policy. The instruction-only variant omits
the thinking toggle. Record the installed model IDs from `ollama list` and
avoid concurrent inference. Cold-load latency and available RAM can differ;
compare descriptive per-case and warm latency, not a controlled hardware trial.
No model superiority is assumed. The challenge suite is development data,
not an independent final evaluation. No paid API is required.

## Qwen3 instruction-only comparison (operator-reported)

Same 32-case challenge: qwen3:4b-instruct passed 22/32 (68.75%), 8/16
supported (50%), 14/16 unsupported (87.5%); 4 unexpected abstentions,
2 execution errors, 2 wrong scopes and 2 inappropriate answers. Median
supported latency 7.21075 s. Original qwen3:4b: 19/32, 13/16 supported,
6/16 unsupported, median 7.6943 s. Neither qualifies for autonomous reporting.
Retain both and the review-first browser; no default change or model winner.
One run per variant on one synthetic snapshot is descriptive, not a definitive
comparison. Prioritize data/metric coverage before further model tuning.
