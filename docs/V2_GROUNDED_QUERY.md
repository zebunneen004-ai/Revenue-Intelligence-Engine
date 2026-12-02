# Grounded query tools

The analyst tools use only hash-verified advanced synthetic captures. A strict
structured query contract allows open/weighted pipeline, review queue and the
full-snapshot duplicate screen. Market, category, type, owner and closing
period filters are allowlisted; priority and flag apply only to review queries.
Unknown fields or values fail closed. Exact supported natural-language phrases
are a limited offline interpreter, not an LLM. Unrecognised questions abstain;
no external requests, writes or arbitrary SQL are performed. The demo prints
answers and saves full evidence to analyst_answers.json in the snapshot folder.
Historical comparisons, activity, quota, true revenue and follow-up context are
not yet supported by this interface. Future LLM integration must validate
tool calls and keep numerical rendering grounded in these results.
