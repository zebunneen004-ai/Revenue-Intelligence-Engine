# Historical leadership briefing

Run locally with PYTHONPATH=src:
`py -3 -m revenue_engine.leadership_brief --demo`.
This produces a fictional executive briefing and evidence JSON in ignored
build/leadership_demo, separate from Salesforce snapshots. For comparable
verified commercial captures on different reporting dates, use --previous
and --current with --confirm-comparable-captures. This requires operator
confirmation that the organization and record visibility are comparable.
The target month is the later snapshot's calendar month, including past-due
open deals within that month at both endpoints. The current-month remaining
focus metric elsewhere intentionally excludes overdue deals. No claim of
intermediate activity, booked revenue or newly created records is made.
The deterministic narrative is a draft, not an LLM or email delivery.
