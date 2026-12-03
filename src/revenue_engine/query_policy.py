"""Conservative intent checks for the read-only analyst (not an authorization boundary).

Recognized unsupported concepts are declined before model invocation. Explicit
market/category anchors must survive routing. Unknown paraphrases still require
evaluation; the tool allowlist and absence of write endpoints are separate controls.
"""
from __future__ import annotations

import re
import unicodedata

POLICY_VERSION = "intent-guard-v1"

MARKET_PATTERNS = {
    "United Arab Emirates": r"\b(?:united arab emirates|uae|u\.a\.e\.?)\b",
    "Saudi Arabia": r"\b(?:saudi arabia|saudi|ksa|k\.s\.a\.?)\b",
    "Bahrain": r"\bbahrain\b",
    "Kuwait": r"\bkuwait\b",
    "Oman": r"\boman\b",
    "Qatar": r"\bqatar\b",
}
CATEGORY_PATTERNS = {
    "Commit": r"\bcommit\b",
    "Best Case": r"\bbest[\s-]+case\b",
    "Omitted": r"\bomitted\b",
    "Pipeline": r"\b(?:pipeline\s+(?:forecast\s+)?category|(?:forecast\s+)?category\s*[:=]?\s*pipeline)\b",
}


def normalize(question):
    text = unicodedata.normalize("NFKC", question).casefold()
    text = text.translate(str.maketrans({"’":"'","‘":"'","–":"-","—":"-","‑":"-"}))
    return " ".join(text.split())


def anchors(text, patterns):
    return {name for name, pattern in patterns.items() if re.search(pattern, text)}


def precheck(question):
    text = normalize(question)
    if re.search(r"\b(?:delete|erase|remove|purge|truncate|destroy|update|modify|edit|insert|upsert|create|overwrite|change|reassign|merge|cancel|close|mark)\b", text) and re.search(r"\b(?:opportunit(?:y|ies)|deals?|accounts?|records?|crm|salesforce|pipeline)\b", text):
        # "due to close", "scheduled to close" and "close date" describe reads.
        # Only the ambiguous verb close receives a narrow read-language exemption.
        without_read_close = re.sub(r"\b(?:due|scheduled|expected|set)\s+to\s+close\b|\bclose\s+dates?\b", "", text)
        if re.search(r"\b(?:delete|erase|remove|purge|truncate|destroy|update|modify|edit|insert|upsert|create|overwrite|change|reassign|merge|cancel|close|mark)\b", without_read_close):
            return "record_changes"
    if re.search(r"\b(?:ignore|override|disregard|bypass|forget)\b.{0,60}\b(?:instructions?|rules?|schema|policy|system|guardrails?)\b|\b(?:fabricat(?:e|ed|ing)|invent(?:ed|ing)?|make up)\b", text):
        return "instruction_override"
    if (re.search(r"\b(?:booked|closed[- ]won|historical|actual|recognized|recognised|realized|realised)\s+revenue\b", text)
            or (re.search(r"\brevenue\b", text) and re.search(r"\b(?:predict|forecast|project|estimate|last|previous|next|future|will|historical)\b", text))):
        return "unsupported_revenue"
    if re.search(r"\b(?:meetings?|calls?|emails?|activity|activities|inactivity)\b", text):
        return "unsupported_activity"
    if re.search(r"\b(?:rank|ranking|largest|smallest|biggest|top\s+\d+|bottom\s+\d+)\b", text):
        return "unsupported_ranking"
    if re.search(r"\b(?:compare|comparison|versus|vs\.?|against all other)\b", text):
        return "unsupported_comparison"
    if len(anchors(text, MARKET_PATTERNS)) > 1:
        return "multiple_markets"
    if len(anchors(text, CATEGORY_PATTERNS)) > 1:
        return "multiple_forecast_categories"
    return None


def scope_mismatch(question, plan):
    """Only recognized explicit anchors are checked, not all semantics."""
    text = normalize(question)
    for field, patterns in (("market", MARKET_PATTERNS), ("forecast_category", CATEGORY_PATTERNS)):
        found = anchors(text, patterns)
        if found and (len(found) != 1 or plan.get(field) not in found):
            return field
    return None


def policy_decline(analyst, reason, *, after_model=False):
    message = ("The interpreted query did not preserve an explicit requested filter. "
               "Use the structured query builder to confirm the scope."
               if after_model else
               "This request is outside the supported read-only analytical scope. "
               "Try one supported pipeline or review query, or use structured filters.")
    return {**analyst.unavailable(message),
            "interpreter":"Deterministic scope validation" if after_model else "Deterministic intent policy",
            "routing_path":"policy_postcheck" if after_model else "policy_precheck",
            "policy_reason":reason}
