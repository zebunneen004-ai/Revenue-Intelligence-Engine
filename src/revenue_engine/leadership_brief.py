"""Compare dated commercial snapshots and draft evidence-backed weekly highlights."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import json
from pathlib import Path

from .commercial_brief import load_commercial, money, percent
from .v2_pipeline import make_snapshot, reconcile


def compare(previous, current, *, source):
    pm, ps, pr = previous
    cm, cs, cr = current
    def normalized(m, s, rows):
        if len(rows) != m["records"]:
            raise ValueError("Commercial population count mismatch")
        snap = make_snapshot(
            [dict(opportunity_id=r["opportunity_id"], status=r["status"],
                  amount=f"{r['amount_minor_units']//100}.{r['amount_minor_units']%100:02d}", currency=m["currency"]) for r in rows],
            as_of=date.fromisoformat(m["as_of"]), scope=m["scope"], currency=m["currency"])
        if sum(r.cents for r in snap.rows.values() if r.status == "open") != s["open_pipeline_minor_units"]:
            raise ValueError("Commercial population value mismatch")
        return snap
    a, b = normalized(pm, ps, pr), normalized(cm, cs, cr)
    movement = reconcile(a, b)
    old = {r["opportunity_id"]: r for r in pr}
    new = {r["opportunity_id"]: r for r in cr}
    target = (b.as_of.year, b.as_of.month)
    def in_cohort(r):
        return r is not None and r["status"] == "open" and r["forecast_category"] in ("Commit","Best Case") and (r["close_date"].year,r["close_date"].month) == target
    forecast_evidence, slips, outcomes = [], [], []
    for oid in sorted(old.keys() | new.keys()):
        x,y = old.get(oid),new.get(oid)
        before = x["amount_minor_units"] if in_cohort(x) else 0
        after = y["amount_minor_units"] if in_cohort(y) else 0
        if in_cohort(x) != in_cohort(y) or before != after:
            if not in_cohort(x):
                reason = "newly_observed" if x is None else "reopened" if x["status"] != "open" else "entered_cohort"
            elif not in_cohort(y):
                reason = "missing" if y is None else "closed_"+y["status"] if y["status"] != "open" else "left_cohort"
            else:
                reason = "amount_change"
            forecast_evidence.append(dict(opportunity_id=oid,reason=reason,before=before,after=after,delta=after-before,
                previous_category=x["forecast_category"] if x else None,current_category=y["forecast_category"] if y else None,
                previous_close=x["close_date"].isoformat() if x else None,current_close=y["close_date"].isoformat() if y else None))
        if x and y and x["status"] == y["status"] == "open" and y["close_date"] > x["close_date"]:
            slips.append(dict(opportunity_id=oid,previous_close=x["close_date"].isoformat(),current_close=y["close_date"].isoformat(),
                days_pushed=(y["close_date"]-x["close_date"]).days,
                crossed_month=(x["close_date"].year,x["close_date"].month)!=(y["close_date"].year,y["close_date"].month),
                current_amount_minor_units=y["amount_minor_units"]))
        if x and y and x["status"] == "open" and y["status"] in ("won","lost"):
            outcomes.append(dict(opportunity_id=oid,status=y["status"],current_amount_minor_units=y["amount_minor_units"],prior_open_minor_units=x["amount_minor_units"]))
    opening = sum(r["amount_minor_units"] for r in pr if in_cohort(r))
    closing = sum(r["amount_minor_units"] for r in cr if in_cohort(r))
    if opening + sum(r["delta"] for r in forecast_evidence) != closing:
        raise ValueError("Commit/Best Case cohort failed reconciliation")
    groups = defaultdict(lambda: {"count":0,"delta_minor_units":0})
    for r in forecast_evidence:
        g = groups[r["reason"]]
        g["count"] += 1
        g["delta_minor_units"] += r["delta"]
    return {"source":source,"days_between_captures":(b.as_of-a.as_of).days,
            "movement":movement,"target_month":f"{target[0]:04d}-{target[1]:02d}",
            "commit_best_case":{"opening_minor_units":opening,"closing_minor_units":closing,"delta_minor_units":closing-opening,
                "groups":dict(groups),"evidence":forecast_evidence},
            "close_date_pushes":slips,"observed_open_to_closed":outcomes,
            "limitations":["Same target calendar month at both endpoints, including open deals with past close dates in that month.",
                "Closing date changes are observed between endpoints; no intermediate field history is available.",
                "Newly observed is not necessarily newly created; missing does not establish a loss.",
                "Observed open-to-closed transitions use current opportunity amounts, not booked or recognised revenue.",
                "No causal explanation, activity history, duplicate finding or calibrated forecast is inferred.",
                "Capture mode requires operator confirmation of comparable organization and visibility; completeness is not independently proven."]}


def demo():
    # Explicit scenario with known transitions; no Salesforce data is used.
    def build(day, items):
        rows=[dict(opportunity_id="HIST-DEMO-"+i,status=s,amount_minor_units=v*100,
                   forecast_category=cat,close_date=date.fromisoformat(d)) for i,s,v,cat,d in items]
        return ({"as_of":day,"scope":"fictional-commercial-history","currency":"USD","records":len(rows)},
                {"open_pipeline_minor_units":sum(r["amount_minor_units"] for r in rows if r["status"]=="open")},rows)
    return build("2026-11-25",[
        ("A","open",100000,"Commit","2026-12-12"),("B","open",60000,"Best Case","2026-12-14"),
        ("C","open",80000,"Pipeline","2026-12-20"),("D","open",40000,"Best Case","2026-12-22"),
        ("E","open",20000,"Commit","2026-12-15"),("F","lost",30000,"Omitted","2026-11-20"),
        ("G","open",50000,"Best Case","2026-12-29"),("I","open",90000,"Commit","2026-12-18"),
        ("J","open",70000,"Pipeline","2026-12-24")]), build("2026-12-02",[
        ("A","won",110000,"Closed","2026-12-02"),("B","lost",55000,"Omitted","2026-12-02"),
        ("C","open",100000,"Best Case","2026-12-20"),("D","open",30000,"Best Case","2026-12-22"),
        ("F","open",30000,"Pipeline","2026-12-21"),("G","open",50000,"Best Case","2027-01-15"),
        ("H","open",150000,"Commit","2026-12-28"),("I","open",90000,"Pipeline","2026-12-18"),
        ("J","open",70000,"Pipeline","2026-12-24")])


def render(result):
    m=result["movement"]; c=result["commit_best_case"]; cur=m["currency"]
    def cash(v): return money(v,cur)
    def deals(n): return f"{n} opportunity" if n == 1 else f"{n} opportunities"
    def change(v,base):
        direction="increased" if v>0 else "decreased" if v<0 else "was unchanged"
        return direction if not v else f"{direction} by {cash(abs(v))} ({percent(abs(v),base)})"
    # Assign each cohort movement once, even if both category and date changed.
    drivers = defaultdict(int)
    for row in c["evidence"]:
        reason = row["reason"]
        if reason in ("entered_cohort", "left_cohort"):
            category_changed = row["previous_category"] != row["current_category"]
            month_changed = row["previous_close"][:7] != row["current_close"][:7]
            reason += "_both" if category_changed and month_changed else "_category" if category_changed else "_month"
        if reason == "amount_change":
            reason = "amount_up" if row["delta"] > 0 else "amount_down"
        drivers[reason] += row["delta"]
    if sum(drivers.values()) != c["delta_minor_units"]:
        raise ValueError("Forecast drivers do not reconcile")
    labels = {"newly_observed":"newly observed open deals", "reopened":"reopened deals",
        "entered_cohort_both":"category and month changes into scope", "entered_cohort_category":"category changes into scope",
        "entered_cohort_month":"closing-month changes into scope", "left_cohort_both":"category and month changes out of scope",
        "left_cohort_category":"category changes out of scope", "left_cohort_month":"closing-month changes out of scope",
        "closed_won":"observed wins", "closed_lost":"observed losses", "missing":"missing deals",
        "amount_up":"value increases", "amount_down":"value decreases"}
    def driver_text(sign):
        return "; ".join(f"{cash(abs(v))} from {labels[k]}" for k,v in sorted(drivers.items(),key=lambda x:(-abs(x[1]),x[0])) if v*sign>0)
    positive = driver_text(1)
    negative = driver_text(-1)
    driver_sentence = (" Reductions: "+negative+"." if negative else "") + (" Additions: "+positive+"." if positive else "")
    if not driver_sentence:
        driver_sentence = " No nonzero value movements were observed."
    counts=Counter(r["movement"] for r in m["evidence"])
    moves=m["movement_cents"]
    additions=moves["newly_observed_open"]+moves["reopened"]+moves["amount_increase"]
    slips=result["close_date_pushes"]
    crossed=[r for r in slips if r["crossed_month"]]
    lines=["# Commercial leadership briefing", "",
        "FICTIONAL HISTORICAL DEMONSTRATION — not Salesforce history." if result["source"]=="fictional_demo" else "Synthetic Salesforce captures — not production data.",
        f"Comparison: {m['previous_date']} to {m['current_date']} ({result['days_between_captures']} days).", "",
        "## Key highlights", "",
        f"1. Open pipeline stands at {cash(m['closing_pipeline_cents'])}. It {change(m['net_change_cents'],m['opening_pipeline_cents'])} compared with the earlier capture.",
        f"2. Commit + Best Case for {result['target_month']} stands at {cash(c['closing_minor_units'])}. It {change(c['delta_minor_units'],c['opening_minor_units'])}. Both snapshots use the same target month.{driver_sentence}",
        f"3. Gross open-pipeline additions total {cash(additions)}: {deals(counts['newly_observed_open'])} newly observed as open ({cash(moves['newly_observed_open'])}), {counts['reopened']} reopened ({cash(moves['reopened'])}) and {cash(moves['amount_increase'])} in increases to existing open deals.",
        f"4. {deals(len(slips))} {'remains' if len(slips)==1 else 'remain'} open with a later closing date; {len(crossed)} moved into a later calendar month, representing {cash(sum(r['current_amount_minor_units'] for r in crossed))} in current pipeline.",
        "", "## Observed closures", ""]
    for s in ("won","lost"):
        group=[r for r in result["observed_open_to_closed"] if r["status"]==s]
        lines.append(f"- Open to {s}: {deals(len(group))}, {cash(sum(r['current_amount_minor_units'] for r in group))} at current amounts. Prior open value removed: {cash(sum(r['prior_open_minor_units'] for r in group))}.")
    lines += ["", "## Management follow-up", ""]
    if m["unresolved_missing_count"]:
        lines.append(f"- Investigate {deals(m['unresolved_missing_count'])} previously open and now missing from the latest capture, representing {cash(-moves['missing_from_current'])} of prior pipeline. Do not classify missing records as lost.")
    if crossed:
        lines.append("- Confirm revised closing expectations with owners of deals pushed into a later month.")
    if c["delta_minor_units"]<0:
        lines.append("- Review the opportunity-level Commit/Best Case departures and value changes before updating management expectations.")
    if not m["unresolved_missing_count"] and not crossed and c["delta_minor_units"]>=0:
        lines.append("- No follow-up triggered by these three comparison rules; other risks are not assessed here.")
    lines += ["", "## Reconciliation and evidence", "",
        f"Opening {cash(m['opening_pipeline_cents'])} + net movement {cash(m['net_change_cents'])} = closing {cash(m['closing_pipeline_cents'])} (PASS).",
        "Fixed-month Commit/Best Case reconciliation: PASS. Opportunity IDs and movement amounts are in leadership_brief.json.", "",
        "## Interpretation", ""]+["- "+x for x in result["limitations"]]
    return "\n".join(lines)+"\n"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--demo",action="store_true")
    p.add_argument("--previous",type=Path)
    p.add_argument("--current",type=Path)
    p.add_argument("--confirm-comparable-captures",action="store_true")
    args=p.parse_args()
    if args.demo and (args.previous or args.current or args.confirm_comparable_captures):
        p.error("Demo cannot be mixed with capture mode")
    if not args.demo and not (args.previous and args.current and args.confirm_comparable_captures):
        p.error("Supply both capture folders and confirm comparable captures")
    try:
        a,b=demo() if args.demo else (load_commercial(args.previous),load_commercial(args.current))
        result=compare(a,b,source="fictional_demo" if args.demo else "synthetic_salesforce_captures")
        out=Path("build")/("leadership_demo" if args.demo else "leadership_reports")/(result["movement"]["previous_date"]+"_to_"+result["movement"]["current_date"])
        out.mkdir(parents=True,exist_ok=True)
        brief=render(result)
        (out/"leadership_brief.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
        (out/"leadership_brief.md").write_text(brief,encoding="utf-8")
        from .leadership_workspace import render_workspace
        (out/"leadership_workspace.html").write_text(render_workspace(result),encoding="utf-8")
        print(brief)
        print("PASS — saved:",out.resolve())
        return 0
    except (ValueError,OSError,KeyError,TypeError,ArithmeticError) as exc:
        print("Leadership comparison failed:",exc)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
