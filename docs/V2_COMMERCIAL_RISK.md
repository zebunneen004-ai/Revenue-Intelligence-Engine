# V2 product positioning and review queue

Salesforce remains the official CRM and source of truth. The application is
a read-only analyst copilot: primarily an analyst workspace that produces
reviewable evidence and leadership drafts for existing reporting channels.
It is not a replacement CRM or a requirement for managers to adopt another
system. Public demonstration uses independent branding and fictional data;
employer use requires approval.

Run the commercial_risk module against a verified advanced snapshot.
The review queue is mutually exclusive by priority but flags can overlap.
Candidate duplicate groups use exact account, owner, amount and close date,
not product/contact identity. Hypothetical keep-one scenarios never modify
or exclude records. No matches do not rule out duplicates. Activity,
representative roles, targets and model-based loss probabilities are not
available yet. All suggested actions and thresholds require human review.

The risk command also generates commercial_risk.html beside the evidence JSON.
This offline workspace filters unique flagged records by priority, flag, market
and owner ID, with exact filtered financial totals. Duplicate screening and
owner action summaries are explicitly full-snapshot views. No CRM writes or
network access are performed. This is a functional prototype, not final UI.
