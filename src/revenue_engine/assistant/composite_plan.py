"""Compose independently scoped analytical operations; validate the entire plan before execution."""
import re
from ..grounded_query import QUESTIONS, METRICS
from ..lead_workspace import CommercialWorkspace, LEAD_METRICS, LEAD_QUESTIONS, is_lead_question
from .lead_router import propose_lead
from ..query_policy import normalize
from .multi_query import plan_metadata, is_multi_question, explicit_metrics
from .country_ranking import ranking_question, propose as rank_propose, validate as rank_validate, execute as rank_execute
from .comparison_router import comparison_question, propose_comparison
from .analytical_comparison import config, compare

# Split only explicit independent command boundaries. Never split a country
# list, metric list, comparison operand, or ordinary "and" within a scope.
# Preserve the original text of each clause for the existing interpreters.
COMMAND = r"(?:rank|compare|show|give|tell|what|which|how|list|calculate|identify)"
BOUNDARY = re.compile(
    r"\s*;\s*"
    r"|(?:[.?!]\s+|,\s+|\s+)(?:(?:and\s+then|and\s+also|also|then|and)\s*,?\s+)(?="+COMMAND+r"\b)"
    r"|[.?!]\s+(?="+COMMAND+r"\b)", re.IGNORECASE)

def split_clauses(question):
    return [part.strip() for part in BOUNDARY.split(question)]

def is_composite_question(question):
    return len(split_clauses(question))>1

def domain(analyst, metric):
    if metric in LEAD_METRICS:
        if not isinstance(analyst, CommercialWorkspace): raise ValueError("Lead snapshot required")
        return analyst.leads
    if metric not in METRICS: raise ValueError("Unsupported metric")
    return analyst.opportunities if isinstance(analyst, CommercialWorkspace) else analyst

def validate_scalar(analyst, q):
    if not isinstance(q,dict) or not isinstance(q.get("metric"),str):
        raise ValueError("Invalid scalar query")
    a=domain(analyst,q["metric"])
    if q["metric"] in LEAD_METRICS: a.validate(q)
    else: a.validate_query(q)

def validate_comparison(analyst,q):
    if not isinstance(q,dict) or set(q)!={"metric","dimension","values","filters"}:
        raise ValueError("Invalid comparison request")
    metric,dim,values,filters=(q[k] for k in ("metric","dimension","values","filters"))
    if not isinstance(metric,str) or not isinstance(dim,str): raise ValueError("Invalid comparison metric or dimension")
    allowed=config(analyst).get(metric,{}).get(dim,[])
    if not isinstance(values,list) or not 2<=len(values)<=8 or any(not isinstance(v,str) or v not in allowed for v in values) or len(set(values))!=len(values):
        raise ValueError("Invalid comparison groups")
    if not isinstance(filters,dict) or {"metric",dim,"lead_group_by"} & filters.keys(): raise ValueError("Invalid common filters")
    for v in values: validate_scalar(analyst,{"metric":metric,**filters,dim:v})

def validate(analyst,steps):
    if not isinstance(steps,list) or not 2<=len(steps)<=4: raise ValueError("Require two to four operations")
    seen=[]
    for step in steps:
        if not isinstance(step,dict) or set(step)!={"kind","request"} or step in seen: raise ValueError("Invalid or duplicate operation")
        seen.append(step)
        kind,q=step["kind"],step["request"]
        if kind=="query": validate_scalar(analyst,q)
        elif kind=="ranking": rank_validate(analyst,q)
        elif kind=="comparison": validate_comparison(analyst,q)
        else: raise ValueError("Unknown operation")
    return steps

def propose(analyst,question,router):
    a=analyst.opportunities if isinstance(analyst,CommercialWorkspace) else analyst
    def decline(message):
        return {**a.unavailable(message),"interpreter":"Composite plan validation"}
    clauses=split_clauses(question)
    if not 2<=len(clauses)<=4 or not all(clauses): return decline("Ask two to four independent requests, each with its own complete scope.")
    steps=[]
    for i,clause in enumerate(clauses,1):
        # No calculations during planning, including predefined single metrics.
        key=normalize(clause).rstrip("?.").strip()
        if is_multi_question(clause):
            return decline(f"Operation {i} asks for multiple metrics. Separate each metric into its own request.")
        if ranking_question(clause):
            p=rank_propose(analyst,clause)
            kind="ranking"
        elif comparison_question(clause):
            p=propose_comparison(analyst,clause,router)
            kind="comparison"
        else:
            kind="query"
            exact=QUESTIONS.get(key) or LEAD_QUESTIONS.get(key)
            if exact is not None:
                try:
                    validate_scalar(analyst,exact)
                    p=domain(analyst,exact["metric"]).propose(exact)
                except (ValueError,TypeError,KeyError):
                    return decline(f"Operation {i} has no available dataset or scope.")
            elif not getattr(router,"local_only",False):
                return decline(f"Operation {i} needs local AI or a predefined query.")
            elif is_lead_question(clause):
                if not isinstance(analyst,CommercialWorkspace): return decline("Lead snapshot required.")
                p=propose_lead(analyst.leads,clause,router.model)
            else:
                p=router.propose(a,clause)
        if p.get("status")!="confirmation_required":
            return decline(f"Operation {i} could not be planned. No operation was calculated. "+p.get("answer",""))
        q=p["query"] if kind=="query" else p["query"][kind]
        anchors=explicit_metrics(clause)
        if anchors and anchors!={q["metric"]}:
            return decline(f"Operation {i} did not preserve the requested metric.")
        steps.append({"kind":kind,"request":q})
    try: validate(analyst,steps)
    except (ValueError,TypeError,KeyError): return decline("The complete plan did not validate. No operation was calculated.")
    metadata=plan_metadata(analyst,[s["request"] for s in steps])
    return {**metadata,"query":{"composite":steps},"status":"confirmation_required",
            "answer":"Review all independent operations before calculation.",
            "evidence":[],"limitations":["No calculations performed. No cross-dataset joins or dependencies."],
            "interpreter":"Validated composition of existing analytical tools"}

def execute(analyst,steps):
    validate(analyst,steps)
    results=[]
    for step in steps:
        kind,q=step["kind"],step["request"]
        r=(analyst.query(q) if kind=="query" else rank_execute(analyst,q) if kind=="ranking" else compare(analyst,q))
        if r["status"]!="ok": raise ValueError("Composite operation failed")
        results.append(r)
    return {**plan_metadata(analyst,[s["request"] for s in steps]),"query":{"composite":steps},
            "status":"ok","source":"independent_synthetic_snapshot_queries",
            "answer":f"Completed {len(results)} independent analytical operations.",
            "interpreter":"Confirmed composite analytical plan","results":results,"evidence":[],
            "limitations":["Results retain individual scopes, dates and evidence. Do not sum overlapping populations or infer relationships between datasets."]}
