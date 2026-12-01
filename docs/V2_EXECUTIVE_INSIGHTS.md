# Executive insights (V2)

Run `py -3 -m revenue_engine.executive_insights <snapshot-directory>`
with PYTHONPATH=src. This loads and verifies the existing commercial snapshot
and produces executive_insights.md and executive_insights.json in ignored
build/. Every finding includes exact affected minor units, count and evidence
IDs. Findings may overlap and should not be summed. The current deterministic
templates are a single-snapshot review, not weekly movement commentary or an
LLM. No credentials, external services or Salesforce writes are required.
Missing historical and business data are explicitly listed as not assessed.
