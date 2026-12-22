"""Read-only derived monetary metrics with explicit numerator and denominator."""
from ..lead_workspace import CommercialWorkspace
from ..commercial_brief import money

SPECS={
    "average_open_deal":("Average open deal value","open_pipeline","opportunities"),
    "open_pipeline_per_lead":("Open pipeline per captured lead","open_pipeline","leads"),
    "weighted_pipeline_per_lead":("Weighted pipeline per captured lead","weighted_pipeline","leads"),
}

def config(analyst):
    opp=analyst.opportunities if isinstance(analyst,CommercialWorkspace) else analyst
    # A missing opportunity contract is different from a verified empty market list.
    if "market" not in opp.allowed or not callable(getattr(opp,"query",None)):
        return {}
    markets=set(opp.allowed["market"])
    result={"average_open_deal":{"label":SPECS["average_open_deal"][0],"countries":sorted(markets)}}
    if isinstance(analyst,CommercialWorkspace) and "lead_country" in analyst.leads.allowed:
        common=markets & set(analyst.leads.allowed["lead_country"])
        for key in ("open_pipeline_per_lead","weighted_pipeline_per_lead"):
            result[key]={"label":SPECS[key][0],"countries":sorted(common)}
    return result

def rounded_ratio(n,d):
    if type(n) is not int or type(d) is not int or d<=0:
        raise ValueError("Invalid ratio inputs")
    q,r=divmod(abs(n),d)
    return (-1 if n<0 else 1)*(q+int(2*r>=d))

def execute(analyst,request):
    if not isinstance(request,dict) or set(request)-{"metric","country"}:
        raise ValueError("Invalid derived request")
    metric=request.get("metric")
    available=config(analyst)
    if not isinstance(metric,str) or metric not in available:
        raise ValueError("Unsupported derived metric")
    country=request.get("country")
    if "country" in request and (not isinstance(country,str) or country not in available[metric]["countries"]):
        raise ValueError("Country not observed in required datasets")
    label,base_metric,denom_kind=SPECS[metric]
    opp=analyst.opportunities if isinstance(analyst,CommercialWorkspace) else analyst
    numerator=opp.query({"metric":base_metric,**({"market":country} if country else {})})
    if numerator["status"]!="ok":
        raise ValueError("Underlying opportunity query unavailable")
    m=numerator["metrics"]
    amount=m["weighted_minor_units"] if base_metric=="weighted_pipeline" else m["amount_minor_units"]
    evidence=[{**r,"dataset":"opportunity","capture_date":opp.day.isoformat()} for r in numerator["evidence"]]
    dates={"opportunity":opp.day.isoformat()}
    limits=["All captured open opportunities; no close-date restriction. Billing country is not sales territory.",
            "Ratio rounded half up to currency minor units; weighted numerator uses the reported rounded CRM-weighted total.",
            "Saved synthetic Salesforce data only."]
    if denom_kind=="leads":
        leads=analyst.leads
        denominator=leads.query({"metric":"lead_count",**({"lead_country":country} if country else {})})
        if denominator["status"]!="ok":
            raise ValueError("Underlying lead query unavailable")
        count=denominator["metrics"]["leads"]
        dates["lead"]=leads.day.isoformat()
        evidence.extend({**r,"dataset":"lead","capture_date":leads.day.isoformat()} for r in denominator["evidence"])
        limits.extend(["Denominator is all captured leads across creation dates; independent snapshots may have different capture dates.",
                       "Descriptive ratio of two aggregates, not revenue per acquired lead, attribution, conversion value, or a record-level join."])
    else:
        count=m["count"]
    value=rounded_ratio(amount,count) if amount is not None and count else None
    scope=country or "All captured countries"
    unit="lead" if denom_kind=="leads" else "opportunity"
    answer=(f"{label} ({scope}): {money(value,opp.currency)} per {unit}."
            if value is not None else f"{label} unavailable: missing numerator or zero denominator.")
    return {"source":"verified_synthetic_salesforce_snapshot","as_of":opp.day.isoformat(),
            "snapshot_label":"Opportunity "+dates["opportunity"]+" (GST)"+(" · Lead "+dates["lead"]+" (GST)" if "lead" in dates else ""),
            "currency":opp.currency,"query":dict(request),"status":"ok" if value is not None else "unavailable",
            "answer":answer,"metrics":{"numerator_metric":base_metric,"numerator_minor_units":amount,
            "denominator_type":denom_kind,"denominator_count":count,"ratio_minor_units":value,"snapshot_dates":dates},
            "evidence":evidence,"limitations":limits,"interpreter":"Explicit structured derived metric"}
