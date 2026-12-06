# Multi-query analyst (experimental)

The separate Plan multiple metrics button uses a bounded local model schema
to propose 2–4 independent queries. The existing Ask route remains unchanged.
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
