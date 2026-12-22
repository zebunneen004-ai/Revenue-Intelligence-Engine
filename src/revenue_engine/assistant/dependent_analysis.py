"""Bounded dependent analytics: select a country by one metric, then query another."""
from .country_ranking import validate as validate_ranking, execute as rank, domain
from ..lead_workspace import LEAD_METRICS

LABELS={
    "open_pipeline":"Open pipeline",
    "weighted_pipeline":"Weighted pipeline",
    "lead_count":"Captured lead count",
    "lead_conversion":"Lead conversion rate",
    "lead_to_opportunity":"Lead-to-opportunity rate",
}

def config(analyst):
    """Expose only metrics with an available observed-country contract."""
    available={}
    for metric,label in LABELS.items():
        try:
            validate_ranking(analyst,{"metric":metric,"direction":"descending"})
        except (ValueError,TypeError,KeyError,AttributeError):
            continue
        available[metric]=label
    return available if len(available)>=2 else {}

def validate(analyst,request):
    if not isinstance(request,dict) or set(request)!={"select_metric","direction","target_metric"}:
        raise ValueError("Invalid dependent plan fields")
    available=config(analyst)
    first,second,direction=(request[k] for k in ("select_metric","target_metric","direction"))
    if (not isinstance(first,str) or not isinstance(second,str) or first not in available
            or second not in available or first==second or direction not in ("ascending","descending")):
        raise ValueError("Invalid dependent plan")
    return {"metric":first,"direction":direction},second

def execute(analyst,request):
    selection,target=validate(analyst,request)
    first=rank(analyst,selection)
    groups=first["ranking"]["groups"]
    leaders=[g for g in groups if g["rank"]==1]
    source_domain,_=domain(analyst,selection["metric"])
    target_domain,field=domain(analyst,target)
    dates={"selection":source_domain.day.isoformat(),"target":target_domain.day.isoformat()}
    limits=["All captured dates; each metric uses its own snapshot and country definition.",
            "Selection considers all observed country groups in the first metric's dataset; unobserved countries are not assumed zero.",
            "No arbitrary tie-breaking. A missing selection value or tied first rank blocks the dependent query.",
            "Separate aggregates, not attribution, a record join, or causal inference."]
    result={**source_domain.base({"dependent":dict(request)}),"snapshot_label":
            "Selection "+dates["selection"]+" (GST) · Target "+dates["target"]+" (GST)",
            "status":"unavailable","results":[first],"evidence":[],
            "interpreter":"Explicit structured dependent calculation","limitations":limits}
    if any(g["rank"] is None for g in groups):
        return {**result,"answer":"Dependent analysis unavailable: a selection group has no available value, so the extreme cannot be established."}
    if len(leaders)!=1:
        return {**result,"answer":"Dependent analysis unavailable: no unique first-ranked country. Choose a country explicitly or use a different selection metric."}
    country=leaders[0]["group"]
    if country not in target_domain.allowed.get(field,[]):
        return {**result,"answer":f"{country} ranks first, but is not observed in the target dataset. No target value was assumed."}
    second=target_domain.query({"metric":target,field:country})
    key={"open_pipeline":"amount_minor_units","weighted_pipeline":"weighted_minor_units","lead_count":"leads",
         "lead_conversion":"lead_conversion_pct","lead_to_opportunity":"lead_to_opportunity_pct"}[target]
    if second["status"]!="ok" or second["metrics"].get(key) is None:
        return {**result,"results":[first,second],"answer":f"{country} ranks first, but its target metric is unavailable."}
    extreme="highest" if selection["direction"]=="descending" else "lowest"
    return {**result,"status":"ok","results":[first,second],
            "answer":f"{country} has the {extreme} {LABELS[selection['metric']].lower()} ({leaders[0]['value']}). For that country: {second['answer']}",
            "selected_country":country}
