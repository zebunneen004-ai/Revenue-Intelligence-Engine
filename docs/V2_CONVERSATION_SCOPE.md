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
Live browser validation: user reported a completed Saudi Arabia → UAE → comparison sequence at commit 142a030 on 2026-12-06. Observed results: 60%, 45%, and −15 percentage points with 40 supporting records. This is one verified workflow, not unrestricted conversational capability.

The browser permits only one pending proposal: other submission buttons and the
question input are disabled until confirmation or rejection; clearing the
conversation discards the pending proposal. Polite comparison requests such as
'Can you compare the two?' are supported, without broadening date/filter scope.
Automated markup checks are not a substitute for a real browser interaction test.
