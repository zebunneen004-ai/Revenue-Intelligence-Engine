"""Deterministic management summaries for already-calculated comparisons."""
from decimal import Decimal
from ..commercial_brief import money

LABELS = {
    "open_pipeline": "open pipeline",
    "weighted_pipeline": "weighted pipeline",
    "lead_count": "lead count",
    "lead_conversion": "lead conversion rate",
    "lead_to_opportunity": "lead-to-opportunity rate",
}

def summarize_comparison(metric, groups, currency):
    """Describe existing values and baseline differences; never infer causes."""
    label = LABELS[metric]
    first = groups[0]
    baseline = first["group"]
    numerator = {"lead_conversion": "converted_leads",
                 "lead_to_opportunity": "leads_linked_to_opportunity"}.get(metric)

    def value_text(g):
        if g["raw_value"] is None:
            if numerator:
                return "unavailable (no leads in the selected cohort)"
            if metric == "weighted_pipeline":
                m = g.get("metrics", {})
                if "probability_covered_count" in m and "count" in m:
                    return (f"unavailable (CRM probability present for "
                            f"{m['probability_covered_count']} of {m['count']} opportunities)")
                return "unavailable (incomplete CRM probabilities)"
            return "unavailable"
        value = g["value"]
        if numerator:
            m = g["metrics"]
            value += f" ({m[numerator]} of {m['leads']} leads)"
        return value

    parts = [f"{baseline}: {label} is {value_text(first)}."]
    for g in groups[1:]:
        name = g["group"]
        sentence = f"{name}: {value_text(g)}."
        if g["difference_raw"] is None:
            sentence += " A difference cannot be calculated because a group value is unavailable."
        else:
            delta = Decimal(g["difference_raw"])
            if delta == 0:
                if numerator and g.get("difference_exact_zero") is False:
                    sentence += f" The difference from {baseline} rounds to 0.00 percentage points."
                else:
                    sentence += f" Same reported value as {baseline}."
            else:
                magnitude = abs(delta)
                if numerator:
                    display = f"{magnitude:.2f} percentage points"
                elif metric == "lead_count":
                    display = f"{int(magnitude)} {'lead' if magnitude == 1 else 'leads'}"
                else:
                    display = money(int(magnitude), currency)
                direction = "higher" if delta > 0 else "lower"
                sentence += f" This is {display} {direction} than {baseline}."
        parts.append(sentence)
    return " ".join(parts)
