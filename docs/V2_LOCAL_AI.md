# Local AI mode (no paid API required)

Install Ollama for Windows from its official site. Disable cloud features
with OLLAMA_NO_CLOUD=1 in the environment of the Ollama process and restart
Ollama; keep its server bound to loopback. Download a supported local model
tag (qwen3:1.7b, qwen3:4b, qwen3:4b-instruct or qwen3:8b) based on available hardware. Start the
analyst workspace with --local-ai --local-model qwen3:4b --open.
No API key or paid provider is required. Only the static schema and question
text are sent to the fixed local endpoint, with proxies and redirects disabled.
No automatic cloud fallback. The original offline mode is unchanged; the
paid OpenAI mode is an independent explicit opt-in and not required.
Model interpretation quality and latency must be measured on the user's
hardware. Mock tests are not a live local model benchmark. Local use does not
by itself authorize processing employer data. The application does not yet
independently attest to Ollama cloud configuration; disable it before use.

## Browser review checkpoint

Non-predefined AI questions now return an unverified, schema- and snapshot-validated
query suggestion with no financial metrics or evidence. Review all filters and
explicitly confirm to submit the structured query, or reject and rephrase.
Exact predefined questions and manually structured queries still calculate directly.
The automatic router ask method remains for synthetic development benchmarks only.
This review is not an authorization boundary and cannot guarantee intent correctness.

## Instruction-only comparison candidate

The official qwen3:4b-instruct tag is supported in both the browser and benchmark.
The dedicated instruction-only variant omits the thinking toggle; all other
request parameters, query schema, intent policy, and confirmation safeguards
remain unchanged. Existing qwen3:4b remains the default until evaluation.
