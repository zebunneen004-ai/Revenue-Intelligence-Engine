"""Bounded same-snapshot, like-for-like comparisons using existing query engines."""
from decimal import Decimal
from fractions import Fraction
from ..commercial_brief import money
from .management_summary import summarize_comparison

# Each metric has a primary value, units, and valid disjoint grouping dimensions.
SPECS = {
    "open_pipeline": ("amount_minor_units","money",("market","forecast_category","opportunity_type","owner_id")),
    "weighted_pipeline": ("weighted_minor_units","money",("market","forecast_category","opportunity_type","owner_id")),
    "lead_count": ("leads","count",("lead_country","lead_source","lead_owner_id")),
    "lead_conversion": ("lead_conversion_pct","percentage_points",("lead_country","lead_source","lead_owner_id")),
    "lead_to_opportunity": ("lead_to_opportunity_pct","percentage_points",("lead_country","lead_source","lead_owner_id")),
}

RATE_NUMERATORS = {"lead_conversion": "converted_leads",
                   "lead_to_opportunity": "leads_linked_to_opportunity"}


def exact_rate(metric, metrics):
    """Percentage as a rational number; no division rounding."""
    numerator, denominator = metrics[RATE_NUMERATORS[metric]], metrics["leads"]
    if (type(numerator) is not int or type(denominator) is not int
            or not 0 <= numerator <= denominator):
        raise ValueError("Invalid rate counts")
    return Fraction(100 * numerator, denominator) if denominator else None


def round_percentage_points(value):
    """Round a rational percentage-point difference half away from zero."""
    scaled = abs(value) * 100
    whole, remainder = divmod(scaled.numerator, scaled.denominator)
    cents = whole + int(2 * remainder >= scaled.denominator)
    return Decimal(-cents if value < 0 else cents).scaleb(-2)


def config(analyst):
    return {metric: {field:analyst.allowed[field] for field in dims if field in analyst.allowed and len(analyst.allowed[field])>=2}
            for metric,(_,_,dims) in SPECS.items()
            if metric in getattr(analyst,"metrics",("open_pipeline","weighted_pipeline"))}

def compare(analyst, request):
    if not isinstance(request,dict) or set(request)!={"metric","dimension","values","filters"}:
        raise ValueError("Invalid comparison fields")
    metric,dim,values,filters=(request[k] for k in ("metric","dimension","values","filters"))
    choices=config(analyst)
    if not isinstance(metric,str) or metric not in choices or not isinstance(dim,str) or dim not in choices[metric]:
        raise ValueError("Unsupported comparison dimension")
    if (not isinstance(values,list) or not 2<=len(values)<=8
            or any(not isinstance(v,str) or v not in choices[metric][dim] for v in values)
            or len(set(values))!=len(values)):
        raise ValueError("Select 2 to 8 distinct valid groups")
    if not isinstance(filters,dict) or {"metric",dim,"lead_group_by"} & filters.keys():
        raise ValueError("Invalid common filters")
    key,unit,_=SPECS[metric]
    comparisons,evidence,seen,limitations=[],[],set(),[]
    baseline=None
    source=as_of=currency=None
    for i,v in enumerate(values):
        result=analyst.query({"metric":metric,**filters,dim:v})
        if result["status"]!="ok":
            raise ValueError("Comparison calculation did not complete")
        if i==0:
            source,as_of,currency=result["source"],result["as_of"],result.get("currency")
        elif (source,as_of,currency)!=(result["source"],result["as_of"],result.get("currency")):
            raise ValueError("Incompatible snapshot or currency")
        m=result["metrics"]
        value=m[key]
        numeric=Decimal(str(value)) if value is not None else None
        comparable = exact_rate(metric, m) if unit=="percentage_points" else numeric
        if (comparable is None) != (numeric is None):
            raise ValueError("Rate availability does not match counts")
        if i==0: baseline=comparable
        exact_delta=comparable-baseline if comparable is not None and baseline is not None else None
        delta=(round_percentage_points(exact_delta) if unit=="percentage_points" and exact_delta is not None
               else exact_delta)
        def display(n):
            if n is None: return "Unavailable"
            if unit=="money": return money(int(n),currency)
            if unit=="percentage_points": return f"{n:.2f}%"
            return str(int(n))
        def delta_display(n):
            if n is None: return "Unavailable"
            if unit=="percentage_points": return f"{n:+.2f} pp"
            if unit=="money": return ("+" if n>0 else "")+money(int(n),currency)
            return f"{int(n):+d}"
        comparisons.append({"group":v,"value":display(numeric),"difference_from_first":delta_display(delta),
                            "raw_value":value,"difference_raw":str(delta) if delta is not None else None,
                            "metrics":m,
                            **({"difference_exact_zero": exact_delta == 0 if exact_delta is not None else None}
                               if unit=="percentage_points" else {})})
        for row in result["evidence"]:
            rid=row.get("lead_id") or row.get("opportunity_id")
            if not rid or rid in seen:
                raise ValueError("Comparison evidence overlaps or lacks ID")
            seen.add(rid)
            evidence.append({**row,"comparison_group":v})
        for limit in result["limitations"]:
            if limit not in limitations: limitations.append(limit)
    return {"status":"ok","source":source,"as_of":as_of,"currency":currency,
            "query":{"comparison":request},"answer":summarize_comparison(metric, comparisons, currency),
            "comparison":{"metric":metric,"dimension":dim,"unit":unit,"baseline":values[0],"groups":comparisons},
            "evidence":evidence,"limitations":limitations+[
                "Same metric and common filters for every group; differences are group minus first group.",
                "Rates are compared in percentage points, not relative percent changes. No cross-dataset joins or ranking.",
                "Unavailable values are not treated as zero. Groups are not summed to infer a total."]+
                (["Percentage-point differences use the original integer lead counts and are rounded once to two decimal places (half away from zero). Displayed rates are rounded separately."] if unit=="percentage_points" else [])}
