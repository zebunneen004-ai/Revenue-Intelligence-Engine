# Advanced commercial capture
Run the advanced_commercial module with the existing Developer Edition domain,
USD, and confirmed single-currency flag. It extends the existing read-only
capture with Probability and NextStep in the same opportunity query; only
probability and next-step presence are stored. The original commercial schema
remains unchanged. The additional JSON is hash-checked and reconciled by ID.
The output JSON includes evidence IDs for every group and indicator. Markdown
contains management review suggestions. Periods overlap, and weighted pipeline
is CRM-probability arithmetic, not predictive revenue. No LLM is used.
