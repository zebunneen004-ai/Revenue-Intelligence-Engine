"""Validated lead queries, and a workspace that keeps leads and opportunities separate."""
from __future__ import annotations

from datetime import timedelta
import re

from .lead_analytics import analyze
from .salesforce_snapshot import GST
from .salesforce_lead_snapshot import COUNTRIES, load_snapshot  # noqa: F401  (COUNTRIES is imported from here elsewhere)
from .grounded_query import METRICS
from .query_policy import normalize

LEAD_METRICS = ("lead_count","lead_conversion","lead_to_opportunity")
LEAD_PERIODS = ("all","this_month","last_month")
GROUPS = ("country","lead_source","owner_id")
LEAD_FIELDS = ("lead_country","lead_source","lead_owner_id","lead_period","lead_group_by")
LEAD_QUESTIONS = {
    "what is our lead conversion percentage":{"metric":"lead_conversion"},
    "what is our lead-to-opportunity rate":{"metric":"lead_to_opportunity"},
    "how many leads do we have":{"metric":"lead_count"},
}

def is_lead_question(question):
    return bool(re.search(r"\bleads?\b|\blead[- ]to[- ]opportunit(?:y|ies)\b",normalize(question)))

def exact(question):
    return LEAD_QUESTIONS.get(normalize(question).rstrip("?"))


class LeadAnalyst:
    def __init__(self, rows, captured_at, manifest):
        self.rows=rows
        self.captured_at=captured_at
        self.day=captured_at.astimezone(GST).date()
        self.manifest=manifest
        self.allowed={
            "lead_country":sorted({r["country"] for r in rows}),
            "lead_source":sorted({r["lead_source"] for r in rows}),
            "lead_owner_id":sorted({r["owner_id"] for r in rows}),
            "lead_period":list(LEAD_PERIODS),
            "lead_group_by":list(GROUPS),
        }

    @classmethod
    def from_snapshot(cls,folder):
        return cls(*load_snapshot(folder))

    def base(self,query):
        return {"source":"synthetic_salesforce_lead_snapshot","as_of":self.day.isoformat(),
                "currency":None,"query":query,
                "captured_at":self.captured_at.isoformat()}

    def unavailable(self,reason):
        return {**self.base(None),"status":"unavailable","answer":reason,"evidence":[],
                "limitations":["Only supported lead queries on the saved synthetic snapshot."]}

    def validate(self,query):
        if not isinstance(query,dict) or set(query)-({"metric"}|set(LEAD_FIELDS)):
            raise ValueError("Invalid lead query fields")
        if query.get("metric") not in LEAD_METRICS:
            raise ValueError("Invalid lead metric")
        for k,v in query.items():
            if k!="metric" and (not isinstance(v,str) or v not in self.allowed[k]):
                raise ValueError("Unsupported lead filter")

    def propose(self,query):
        self.validate(query)
        return {**self.base(dict(query)),"status":"confirmation_required",
                "answer":"Review the suggested lead metric, creation cohort and filters before calculating.",
                "evidence":[],"limitations":["Unverified AI interpretation; no calculation performed."]}

    def query(self,query):
        self.validate(query)
        period=query.get("lead_period","all")
        start=end=None
        if period=="this_month":
            start=self.day.replace(day=1)
            end=self.day
        elif period=="last_month":
            end=self.day.replace(day=1)-timedelta(days=1)
            start=end.replace(day=1)
        result=analyze(self.rows,self.captured_at,start=start,end=end,
                       country=query.get("lead_country"),source=query.get("lead_source"),
                       owner=query.get("lead_owner_id"))
        m=result["metrics"]
        metric=query["metric"]
        if metric=="lead_count":
            answer=f'{m["leads"]} leads in the selected creation cohort.'
        else:
            key,noun,numerator=("lead_conversion_pct","Lead conversion",m["converted_leads"]) if metric=="lead_conversion" else ("lead_to_opportunity_pct","Lead-to-opportunity conversion",m["leads_linked_to_opportunity"])
            value=m[key]
            answer=(f"{noun}: {value}% ({numerator} of {m['leads']} leads)." if value is not None
                    else f"{noun} unavailable: no leads in the selected creation cohort.")
        group=query.get("lead_group_by")
        return {**self.base(dict(query)),"status":"ok","answer":answer,"metrics":m,
                "breakdown":result["breakdowns"].get(group) if group else None,
                "cohort_scope":result["scope"],"evidence":result["evidence"],
                "limitations":result["limitations"]+list(self.manifest.get("limitations",[]))}

def explicit_creation_period(text):
    """Return allowed creation cohort or None for ambiguous/unsupported time scope.

    Restrict time recognition to explicit supported language. A date-free
    question means all captured creation dates. This is not a semantic parser.
    """
    month_patterns = {
        "this_month": r"\b(?:this|current)\s+(?:calendar\s+)?month\b",
        "last_month": r"\b(?:last|previous)\s+(?:calendar\s+)?month\b",
    }
    found = [key for key,pattern in month_patterns.items() if re.search(pattern,text)]
    remaining = text
    for pattern in month_patterns.values():
        remaining = re.sub(pattern,"",remaining)
    # Unknown date references must not silently become an all-time query.
    if re.search(r"\b(?:days?|weeks?|months?|quarters?|years?|ytd|mtd|qtd|since|before|after|between|today|yesterday|tomorrow|recent(?:ly)?|january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec|20\d{2})\b|\b\d{1,2}[/-]\d{1,2}\b",remaining):
        return None
    if not found:
        return "all"
    if len(found)!=1:
        return None
    # A month alone can mean conversion events; require creation-cohort wording.
    pattern = month_patterns[found[0]]
    if not re.search(r"\b(?:created|generated|acquired|received|added)\s+(?:in\s+|during\s+)?"+pattern,text):
        return None
    return found[0]


class CommercialWorkspace:
    """Compose independent datasets; no joins or mixed-date totals."""
    def __init__(self,opportunities,leads):
        self.opportunities=opportunities
        self.leads=leads
        self.day=opportunities.day
        self.currency=opportunities.currency
        self.allowed={**opportunities.allowed,**leads.allowed}
        self.metrics=list(METRICS)+list(LEAD_METRICS)

    def query(self,query):
        if isinstance(query,dict) and query.get("metric") in LEAD_METRICS:
            return self.leads.query(query)
        return self.opportunities.query(query)

    def ask(self,question):
        q=exact(question)
        if q is not None:
            return {**self.leads.query(q),"interpreter":"Offline predefined lead question","routing_path":"lead_exact"}
        if is_lead_question(question):
            return self.leads.unavailable("Use a predefined lead question, local AI or structured filters.")
        return self.opportunities.ask(question)
