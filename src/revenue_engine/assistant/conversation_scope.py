"""Bounded follow-ups using explicit, browser-session query scopes only."""
import re
from ..query_policy import normalize, MARKET_PATTERNS
from ..lead_workspace import LEAD_METRICS, CommercialWorkspace
from .analytical_comparison import config

METRICS = {"open pipeline":"open_pipeline", "weighted pipeline":"weighted_pipeline",
           "lead count":"lead_count", "lead conversion":"lead_conversion",
           "lead conversion rate":"lead_conversion", "lead-to-opportunity rate":"lead_to_opportunity"}
POLITE_COMPARE = r"(?:(?:can|could|would) you (?:please )?|please )?"

def comparison_followup(text):
    return bool(re.fullmatch(POLITE_COMPARE + r"(?:compare the two|compare them|compare both)(?: please)?", text))
PREFIX = r"(?:what about|how about|and)\s+"

def is_followup(question):
    text = normalize(question).rstrip("?.").strip()
    return comparison_followup(text) or bool(re.match(PREFIX,text))

def propose_followup(analyst, question, history):
    def decline(message):
        return {**(analyst.unavailable(message) if hasattr(analyst,"unavailable") else analyst.opportunities.unavailable(message)),
                "interpreter":"Context validation", "routing_path":"context_unavailable"}
    # History is untrusted client input, never authority or evidence.
    if not isinstance(history,list) or not 1 <= len(history) <= 2:
        return decline("No usable completed query context. Run a single supported query first.")
    def validated(q):
        if not isinstance(q,dict) or q.get("metric") not in METRICS.values():
            raise ValueError("Unsupported previous query")
        lead = q["metric"] in LEAD_METRICS
        if lead and not isinstance(analyst,CommercialWorkspace):
            raise ValueError("No lead snapshot")
        domain = analyst.leads if lead else (analyst.opportunities if isinstance(analyst,CommercialWorkspace) else analyst)
        if lead:
            domain.validate(q)
            if "lead_group_by" in q:
                raise ValueError("Grouped context unsupported")
        else:
            domain.validate_query(q)
        return domain, "lead_country" if lead else "market"
    try:
        domain, field = validated(history[-1])
        latest = dict(history[-1])
        text = normalize(question).rstrip("?.").strip()
        if comparison_followup(text):
            if len(history)!=2:
                return decline("Run two compatible country-specific queries before comparing them.")
            prior = history[0]
            _, prior_field = validated(prior)
            common = {k:v for k,v in latest.items() if k not in (field,"metric")}
            prior_common = {k:v for k,v in prior.items() if k not in (field,"metric")}
            # Missing and explicitly all are equivalent for date filters.
            period = "lead_period" if field=="lead_country" else "period"
            for item in (common,prior_common):
                if item.get(period)=="all":
                    item.pop(period)
            values = [prior.get(field),latest.get(field)]
            if (prior_field!=field or prior["metric"]!=latest["metric"] or common!=prior_common
                    or None in values or values[0]==values[1]):
                return decline("The last two queries must use the same metric and filters, with different countries.")
            choices = config(analyst).get(latest["metric"],{}).get(field,[])
            if any(v not in choices for v in values):
                return decline("The selected countries are unavailable.")
            request = {"metric":latest["metric"],"dimension":field,"values":values,"filters":common}
            return {**domain.base({"comparison":request}),"status":"confirmation_required",
                    "answer":"Review the comparison of your last two completed country queries.",
                    "evidence":[],"limitations":["No calculation performed."],
                    "interpreter":"Deterministic conversation scope; review required","routing_path":"context_comparison"}
        match = re.fullmatch(PREFIX+r"(.+)",text)
        if not match:
            return decline("Use an explicit supported follow-up.")
        target = match.group(1)
        countries = [name for name,pattern in MARKET_PATTERNS.items() if re.fullmatch(pattern,target)]
        if len(countries)==1:
            latest[field]=countries[0]
        elif target in METRICS:
            metric=METRICS[target]
            if (metric in LEAD_METRICS)!=(latest["metric"] in LEAD_METRICS):
                return decline("This switches between independent snapshots. Start a new explicit question.")
            latest["metric"]=metric
        else:
            return decline("This follow-up is not supported. Specify one country or a supported metric, or start a new question.")
        return {**domain.propose(latest),"interpreter":"Deterministic conversation scope; review required",
                "routing_path":"context_followup"}
    except (ValueError,TypeError,KeyError,AttributeError):
        return decline("The previous scope cannot be reused safely. Start a new explicit query.")
