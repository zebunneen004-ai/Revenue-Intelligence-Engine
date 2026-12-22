"""Rank all observed country groups using validated snapshot calculations."""
import re
from decimal import Decimal
from .analytical_comparison import SPECS, exact_rate
from .management_summary import LABELS
from ..commercial_brief import money
from ..lead_workspace import CommercialWorkspace, LEAD_METRICS, is_lead_question
from ..query_policy import normalize

METRIC_NAMES={"open pipeline":"open_pipeline","weighted pipeline":"weighted_pipeline",
              "lead count":"lead_count","lead conversion rate":"lead_conversion",
              "lead conversion":"lead_conversion","lead-to-opportunity rate":"lead_to_opportunity"}
COUNTRY_WORDS=r"(?:countries|gcc countries|markets|gcc markets)"
METRIC_WORDS="(?:"+"|".join(re.escape(x) for x in sorted(METRIC_NAMES,key=len,reverse=True))+")"

def ranking_question(question):
    return bool(re.search(r"\b(?:rank|ranking)\b",normalize(question)))

def domain(analyst,metric):
    if metric in LEAD_METRICS:
        if not isinstance(analyst,CommercialWorkspace):
            raise ValueError("Lead snapshot required")
        return analyst.leads,"lead_country"
    return (analyst.opportunities if isinstance(analyst,CommercialWorkspace) else analyst),"market"

LEAD_SCOPES={"for leads created this month":"this_month","for leads created last month":"last_month"}
OPP_SCOPES={"for the remaining month":"current_month_remaining",
            "closing this month":"current_month_remaining",
            "closing next month":"next_calendar_month",
            "closing in the next 90 days":"next_90_days",
            "with overdue close dates":"past_due"}
DATE_LABELS={"all":"All captured dates","this_month":"Leads created this calendar month through capture",
             "last_month":"Leads created in the previous calendar month",
             "current_month_remaining":"Remaining calendar month, excluding overdue",
             "next_calendar_month":"Next calendar month",
             "next_90_days":"Snapshot date through day 89",
             "past_due":"Close dates before snapshot date"}

def validate(analyst,request):
    if not isinstance(request,dict) or set(request) not in ({"metric","direction"},{"metric","direction","period"}):
        raise ValueError("Invalid ranking scope")
    metric=request["metric"]
    if not isinstance(metric,str) or metric not in SPECS or request["direction"] not in ("descending","ascending"):
        raise ValueError("Invalid ranking metric or order")
    a,dim=domain(analyst,metric)
    period=request.get("period","all")
    field="lead_period" if metric in LEAD_METRICS else "period"
    if not isinstance(period,str) or period not in ({"all",*LEAD_SCOPES.values()} if metric in LEAD_METRICS else {"all",*OPP_SCOPES.values()}):
        raise ValueError("Invalid ranking date scope")
    filters={field:period} if period!="all" else {}
    if metric in LEAD_METRICS: a.validate({"metric":metric,**filters})
    else: a.validate_query({"metric":metric,**filters})
    values=sorted(a.allowed.get(dim,[]))
    if not values:
        raise ValueError("No observed country groups")
    return a,dim,values,filters

def propose(analyst,question):
    a=analyst.opportunities if isinstance(analyst,CommercialWorkspace) else analyst
    if isinstance(analyst,CommercialWorkspace) and is_lead_question(question):
        a=analyst.leads
    text=normalize(question).rstrip("?.").strip()
    scopes={**LEAD_SCOPES,**OPP_SCOPES}
    suffix="|".join(re.escape(x) for x in scopes)
    match=re.fullmatch(r"rank (?:all )?"+COUNTRY_WORDS+r" by ("+METRIC_WORDS+r")(?: ("+suffix+r"))?(?: (highest to lowest|lowest to highest))?",text)
    if not match:
        return {**a.unavailable("Rank one metric with an explicit closing or lead creation cohort. For example: Rank countries by lead conversion rate for leads created this month. An unspecified conversion event period is not supported."),
                "interpreter":"Ranking scope validation"}
    request={"metric":METRIC_NAMES[match[1]],"direction":"ascending" if match[3]=="lowest to highest" else "descending"}
    if match[2]:
        valid_scopes=LEAD_SCOPES if request["metric"] in LEAD_METRICS else OPP_SCOPES
        if match[2] not in valid_scopes:
            return {**a.unavailable("The requested period does not match the metric's dataset."),"interpreter":"Ranking scope validation"}
        request["period"]=valid_scopes[match[2]]
    try:
        a,dim,values,filters=validate(analyst,request)
    except (ValueError,TypeError,KeyError):
        return {**a.unavailable("Required ranking dataset or country groups are unavailable."),"interpreter":"Ranking scope validation"}
    return {**a.base({"ranking":request}),"status":"confirmation_required",
            "answer":"Review the metric, observed countries and sort order before calculating.",
            "ranking_scope":{"dimension":dim,"values":values,"date_label":DATE_LABELS[request.get("period","all")] if filters else ("All captured creation dates" if request["metric"] in LEAD_METRICS else "All close dates")},
            "evidence":[],"limitations":["No ranking calculated before approval."],
            "interpreter":"Deterministic ranking interpretation; review required"}

def execute(analyst,request):
    a,dim,values,filters=validate(analyst,request)
    metric=request["metric"]
    key,unit,_=SPECS[metric]
    groups=[];evidence=[];seen=set();limits=[]
    full=a.query({"metric":metric,**filters})
    if full["status"]!="ok": raise ValueError("Full ranking query failed")
    for v in values:
        result=a.query({"metric":metric,dim:v,**filters})
        if result["status"]!="ok" or any(result.get(k)!=full.get(k) for k in ("source","as_of","currency")):
            raise ValueError("Incompatible ranking source")
        m=result["metrics"];raw=m[key]
        exact=exact_rate(metric,m) if unit=="percentage_points" else Decimal(str(raw)) if raw is not None else None
        if (raw is None)!=(exact is None):
            raise ValueError("Inconsistent ranking availability")
        display=("Unavailable" if raw is None else money(raw,result["currency"]) if unit=="money"
                 else f"{Decimal(str(raw)):.2f}%" if unit=="percentage_points" else str(raw))
        groups.append((exact,{"group":v,"raw_value":raw,"value":display,
                              "count":m["leads"] if metric in LEAD_METRICS else m["count"]}))
        for row in result["evidence"]:
            rid=row.get("lead_id") or row.get("opportunity_id")
            if not rid or rid in seen:
                raise ValueError("Duplicate ranking evidence")
            seen.add(rid);evidence.append({**row,"ranking_group":v})
        for limit in result["limitations"]:
            if limit not in limits: limits.append(limit)
    full_ids=[row.get("lead_id") or row.get("opportunity_id") for row in full["evidence"]]
    if len(full_ids)!=len(seen) or set(full_ids)!=seen:
        raise ValueError("Ranking groups do not cover full query")
    available=[g for g in groups if g[0] is not None]
    unavailable=[g for g in groups if g[0] is None]
    # Stable alphabetical ties; equal values receive equal competition ranks.
    available.sort(key=lambda g:g[0],reverse=request["direction"]=="descending")
    ranked=[]
    last=None;rank=None
    for i,(exact,g) in enumerate(available,1):
        if i==1 or exact!=last: rank=i
        ranked.append({**g,"rank":rank});last=exact
    ranked += [{**g,"rank":None} for _,g in unavailable]
    leaders=[g["group"] for g in ranked if g["rank"]==1]
    extreme="lowest" if request["direction"]=="ascending" else "highest"
    answer=(f"{', '.join(leaders)} {'have' if len(leaders)>1 else 'has'} the {extreme} {LABELS[metric]} ({ranked[0]['value']})."
            if leaders else "No country has an available value for this metric.")
    answer+=f" {len(available)} of {len(values)} observed country groups ranked."
    return {**a.base({"ranking":request}),"status":"ok","answer":answer,
            "ranking":{"metric":metric,"dimension":dim,"direction":request["direction"],"unit":unit,"groups":ranked},
            "evidence":evidence,"interpreter":"Deterministic country ranking",
            "limitations":limits+["Only observed country groups; unobserved countries are not assumed zero.",
              "Date scope: "+DATE_LABELS[request.get("period","all")]+". Unavailable values are unranked. Equal values share a rank; alphabetical order within ties.",
              "Rates rank by exact integer ratios; displayed percentages may round to the same value.",
              "Monetary ranks use reported minor-unit totals, not unrounded intermediate weighted amounts.",
              "Rank does not establish commercial performance or causation."]}
