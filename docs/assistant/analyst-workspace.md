# Local Revenue Analyst workspace
Run with PYTHONPATH=src and:
`python -m revenue_engine.assistant.analyst_workspace <advanced-snapshot> --open`.
The Python server binds to 127.0.0.1 only; default port 8765. Stop with Ctrl+C.
The browser offers supported exact questions and explicit structured filters,
with evidence and source dates. Questions are independent, and the displayed
conversation is browser-session-only; no LLM or contextual follow-up yet.
The local server checks Host, Origin and a random session token, limits
request size, does not log questions and exposes no file or write endpoints.
This is a personal local prototype, not a multi-user or production server.
No external AI service or Salesforce refresh is involved.

## Browser review checkpoint

Non-predefined AI questions now return an unverified, schema- and snapshot-validated
query suggestion with no financial metrics or evidence. Review all filters and
explicitly confirm to submit the structured query, or reject and rephrase.
Exact predefined questions and manually structured queries still calculate directly.
The automatic router ask method remains for synthetic development benchmarks only.
This review is not an authorization boundary and cannot guarantee intent correctness.
