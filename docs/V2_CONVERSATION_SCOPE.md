# Bounded conversational follow-ups

Browser-tab history retains up to two completed single-query scopes (not results or credentials).
Supported phrases: "What about UAE?", "And Qatar?", "What about lead count?",
"Compare the two." Country and same-domain metric changes retain other filters.
Comparisons require two distinct countries and the same metric/common filters.
Each follow-up is a deterministic suggestion requiring explicit confirmation;
no model call or calculation happens until confirmation. Cross-domain switches,
unknown modifiers and unsupported scopes decline. Rejected, failed, unavailable,
grouped or comparison results clear context, as does Clear conversation or reload.
Pending proposals are not added to history. The latest completed query order is
shown; this is not general natural-language memory or an authorization boundary.
The server revalidates client-provided scopes. No persistent conversation storage.
Live browser validation remains pending.
