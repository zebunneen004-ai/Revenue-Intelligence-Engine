# Optional AI query interpretation (synthetic development only)

Default mode remains offline. Start the existing analyst workspace with
--ai --open to explicitly opt in. Enter a separate OpenAI API key at the
masked terminal prompt; never put a key in source, browser or chat.
Requires API access/billing, separate from a ChatGPT subscription.

Uses the OpenAI Responses API, GPT-4.1 mini pinned snapshot, store=false,
strict structured output and a fixed endpoint without redirects. Only
non-predefined question text and static query vocabulary/instructions are
sent; no snapshot, opportunity IDs, financial totals, credentials or prior
conversation are included in the model input. The API key is sent solely
as the authentication header to OpenAI. Do not type employer information
or confidential content into AI mode. store=false is not a guarantee of
zero retention. Use approved infrastructure for any real employer data.

All returned plans are validated locally and passed through the existing
allowlisted analyst. No generated financial narrative is displayed. Exact
questions and structured queries bypass the provider. An invalid plan,
refusal, network failure or unsupported question returns unavailable.
The model can misinterpret intent even when the schema is valid; query
scope is shown for human verification. No follow-up memory, arbitrary
grouping, historical query or drafting capability is included yet.
Mocked tests are not a live API evaluation.

## Browser review checkpoint

Non-predefined AI questions now return an unverified, schema- and snapshot-validated
query suggestion with no financial metrics or evidence. Review all filters and
explicitly confirm to submit the structured query, or reject and rephrase.
Exact predefined questions and manually structured queries still calculate directly.
The automatic router ask method remains for synthetic development benchmarks only.
This review is not an authorization boundary and cannot guarantee intent correctness.
