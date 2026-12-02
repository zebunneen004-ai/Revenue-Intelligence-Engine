"""Prioritised commercial review queue from a verified advanced snapshot."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date
import json
from pathlib import Path

from .advanced_commercial import calculate
from .commercial_brief import load_commercial, verified_bytes, money, percent

PRIORITIES = ("high", "medium", "routine")
ACTIONS = {
    "past_due": "Confirm current status and realistic closing date.",
    "missing_next_step": "Ask the owner to record the next agreed action.",
    "unclassified": "Confirm opportunity type before scoped reporting.",
    "possible_duplicate": "Check product, contact and commercial scope before treating records as duplicates.",
}


def assess(manifest, summary, details, advanced):
    analysis = calculate(manifest, summary, details, advanced)
    day = date.fromisoformat(manifest["as_of"])
    opened = [r for r in details if r["status"] == "open"]
    total = analysis["open"]["amount_minor_units"]
    # Weak matching screen only: no product or contact evidence is available.
    # Exclude zero amounts, and group exact keys to avoid pairwise double counting.
    matches = defaultdict(list)
    for r in opened:
        if r["amount_minor_units"] > 0:
            key = (r["account_id"], r["owner_id"], r["amount_minor_units"], r["close_date"])
            matches[key].append(r)
    candidates, candidate_ids = [], set()
    for key, rows in sorted(matches.items()):
        if len(rows) < 2:
            continue
        ids = sorted(r["opportunity_id"] for r in rows)
        candidate_ids.update(ids)
        value = key[2]
        candidates.append({"account_id":key[0],"owner_id":key[1],"close_date":key[3].isoformat(),
            "opportunity_ids":ids,"count":len(ids),"reported_minor_units":len(ids)*value,
            "hypothetical_keep_one_minor_units":value,
            "hypothetical_reduction_minor_units":(len(ids)-1)*value})
    queue = []
    owners = defaultdict(list)
    for r in opened:
        oid = r["opportunity_id"]
        days = (r["close_date"]-day).days
        committed = r["forecast_category"] in ("Commit","Best Case")
        flags = []
        if days < 0:
            flags.append("past_due")
        if not advanced[oid]["next_step_present"]:
            flags.append("missing_next_step")
        if r["opportunity_type"] == "(Not set)":
            flags.append("unclassified")
        if oid in candidate_ids:
            flags.append("possible_duplicate")
        if not flags:
            continue
        # Transparent review order, not a loss probability or validated risk score.
        high = days < 0 or (committed and "missing_next_step" in flags)
        medium = oid in candidate_ids or ("missing_next_step" in flags and 0 <= days <= 30)
        priority = "high" if high else "medium" if medium else "routine"
        item = {"opportunity_id":oid,"owner_id":r["owner_id"],"market":r["market"],
                "forecast_category":r["forecast_category"],"close_date":r["close_date"].isoformat(),
                "days_until_close":days,"amount_minor_units":r["amount_minor_units"],
                "priority":priority,"flags":flags,"actions":[ACTIONS[f] for f in flags]}
        queue.append(item)
        owners[r["owner_id"]].append(item)
    queue.sort(key=lambda r:(PRIORITIES.index(r["priority"]),-r["amount_minor_units"],r["opportunity_id"]))
    def aggregate(rows):
        return {"count":len(rows),"amount_minor_units":sum(r["amount_minor_units"] for r in rows),
                "opportunity_ids":sorted(r["opportunity_id"] for r in rows)}
    tiers = {p:aggregate([r for r in queue if r["priority"]==p]) for p in PRIORITIES}
    affected = aggregate(queue)
    if sum(g["count"] for g in tiers.values()) != affected["count"] or sum(g["amount_minor_units"] for g in tiers.values()) != affected["amount_minor_units"]:
        raise ValueError("Review tiers do not reconcile")
    reduction = sum(c["hypothetical_reduction_minor_units"] for c in candidates)
    return {"source":"synthetic_salesforce_snapshot","as_of":day.isoformat(),"currency":manifest["currency"],
        "open":analysis["open"],"review_population":affected,"priority_breakdown":tiers,
        "owner_review":{o:{"all_flagged":aggregate(rows),"high":aggregate([r for r in rows if r["priority"]=="high"])} for o,rows in sorted(owners.items())},
        "open_owner_count":len({r["owner_id"] for r in opened}),
        "queue":queue,"possible_duplicate_groups":candidates,"duplicate_screen":{
            "candidate_group_count":len(candidates),"candidate_opportunity_count":len(candidate_ids),
            "reported_pipeline_minor_units":total,"hypothetical_reduction_minor_units":reduction,
            "hypothetical_pipeline_if_all_groups_confirmed_and_one_retained":total-reduction},
        "limitations":["Priority rules are proposed operational triage, not a model or probability of loss.",
            "High: overdue or Commit/Best Case without a next step. Medium: candidate duplicate or missing next step with close date today through day 30. Routine: other flagged records.",
            "Each open opportunity appears once in the queue and one priority tier. Individual flags can overlap.",
            "Duplicate screening matches exact account, owner, positive amount and close date. Product and contact matching are unavailable; matches may be legitimate separate opportunities.",
            "No matches does not establish absence of duplicates. Hypothetical adjustments are illustrative, not actual corrections; every record remains in reported pipeline.",
            "Missing next step is not evidence of inactivity; activity history and quota attainment are not assessed.",
            "Owner IDs are not role or representative names. A single owner cannot support comparative BDM performance.",
            "Synthetic data only. No Salesforce writes, external services or LLM calls."]}


def render(result):
    cur=result["currency"]
    def cash(v): return money(v,cur)
    total=result["open"]["amount_minor_units"]
    a=result["review_population"]; d=result["duplicate_screen"]
    lines=["# Commercial review queue","",f"Reporting date: {result['as_of']} (GST) | Synthetic Salesforce capture only.","",
        f"Reported open pipeline: {cash(total)} across {result['open']['count']} opportunities.",
        f"Unique flagged population: {a['count']} opportunities worth {cash(a['amount_minor_units'])} ({percent(a['amount_minor_units'],total)} of open pipeline).","",
        "## Review priorities",""]
    for p,g in result["priority_breakdown"].items():
        lines.append(f"- {p.capitalize()}: {g['count']} | {cash(g['amount_minor_units'])}")
    lines += ["","## Possible duplicate screening","",
        f"Exact-key candidate groups: {d['candidate_group_count']} ({d['candidate_opportunity_count']} opportunities).",
        f"Reported pipeline remains {cash(total)}. If all candidates were confirmed and only one record per group retained, the hypothetical reduction would be {cash(d['hypothetical_reduction_minor_units'])}, leaving {cash(d['hypothetical_pipeline_if_all_groups_confirmed_and_one_retained'])}.",
        "Validate product, contact and commercial scope before making any adjustment.","",
        "## Owner action summary","",f"Distinct owners in open pipeline: {result['open_owner_count']}."]
    for i,g in enumerate(result["owner_review"].values(),1):
        lines.append(f"- Owner {i} (ID in evidence JSON): {g['all_flagged']['count']} flagged, {g['high']['count']} high priority worth {cash(g['high']['amount_minor_units'])}.")
    lines += ["","## Highest-priority records (first 10)",""]
    for r in result["queue"][:10]:
        lines.append(f"- {r['opportunity_id']} | {r['priority']} | {cash(r['amount_minor_units'])} | "+ " ".join(r["actions"]))
    if not result["queue"]:
        lines.append("No records matched these review rules.")
    lines += ["","Full queue and evidence: commercial_risk.json.","","## Limitations",""]+["- "+v for v in result["limitations"]]
    return "\n".join(lines)+"\n"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot",type=Path)
    args=p.parse_args()
    try:
        m,s,rows=load_commercial(args.snapshot)
        advanced=json.loads(verified_bytes(args.snapshot,"advanced_fields.json",m,"advanced_fields_sha256"))
        result=assess(m,s,rows,advanced)
        brief=render(result)
        (args.snapshot/"commercial_risk.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
        (args.snapshot/"commercial_risk.md").write_text(brief,encoding="utf-8")
        from .risk_workspace import render_workspace
        (args.snapshot/"commercial_risk.html").write_text(render_workspace(result),encoding="utf-8")
        print(brief)
        print("PASS — commercial review queue saved:",args.snapshot.resolve())
        return 0
    except (ValueError,OSError,KeyError,TypeError,ArithmeticError) as exc:
        print("Commercial review failed:",exc)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
