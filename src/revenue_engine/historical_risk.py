"""Compare operational high-priority review populations at two endpoints."""
from .commercial_brief import money

def compare_high_priority(previous, current):
    if previous.day >= current.day or previous.currency != current.currency:
        raise ValueError("Incompatible review endpoints")
    def states(analyst):
        rows = {r["opportunity_id"]:r for r in analyst.rows}
        flagged = analyst.review
        result = {}
        for oid,r in rows.items():
            review = flagged.get(oid)
            result[oid] = {"priority":review["priority"] if review else "not_flagged",
                           "flags":sorted(review["flags"]) if review else [],
                           "amount_minor_units":r["amount_minor_units"],
                           "close_date":r["close_date"].isoformat()}
        return result
    old,new=states(previous),states(current)
    a={k:v for k,v in old.items() if v["priority"]=="high"}
    b={k:v for k,v in new.items() if v["priority"]=="high"}
    evidence=[]
    for oid in sorted(a.keys() | b.keys()):
        before,after=old.get(oid),new.get(oid)
        was_high,is_high=oid in a,oid in b
        opening=a[oid]["amount_minor_units"] if was_high else 0
        closing=b[oid]["amount_minor_units"] if is_high else 0
        if was_high and is_high and before==after:
            continue
        transition="entered" if not was_high else "left" if not is_high else "retained_changed"
        evidence.append({"opportunity_id":oid,"transition":transition,
                         "previous_priority":before["priority"] if before else "not_open_or_not_visible",
                         "current_priority":after["priority"] if after else "not_open_or_not_visible",
                         "previous_flags":before["flags"] if before else None,
                         "current_flags":after["flags"] if after else None,
                         "previous_close_date":before["close_date"] if before else None,
                         "current_close_date":after["close_date"] if after else None,
                         "opening_affected_minor_units":opening,"closing_affected_minor_units":closing,
                         "delta_minor_units":closing-opening})
    opening=sum(v["amount_minor_units"] for v in a.values())
    closing=sum(v["amount_minor_units"] for v in b.values())
    entered=len(b.keys()-a.keys());left=len(a.keys()-b.keys())
    if len(a)+entered-left!=len(b) or opening+sum(r["delta_minor_units"] for r in evidence)!=closing:
        raise ValueError("High-priority review movement failed reconciliation")
    currency=current.currency
    return {"previous_count":len(a),"current_count":len(b),"entered":entered,"left":left,
            "previous_affected_minor_units":opening,"current_affected_minor_units":closing,
            "delta_minor_units":closing-opening,"evidence":evidence,
            "summary":f"High-priority review: {len(a)} opportunities ({money(opening,currency)}) to {len(b)} ({money(closing,currency)}). {entered} entered and {left} left the high-priority population; net affected value change {money(closing-opening,currency)}.",
            "limitation":"Operational review flags, not expected loss. Changes can result from the passage of time or changed records; missing visibility does not establish closure."}
