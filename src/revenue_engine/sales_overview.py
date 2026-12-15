"""Generate a local, auditable commercial overview from verified synthetic captures."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from .grounded_query import Analyst
from .lead_workspace import LeadAnalyst, CommercialWorkspace
from .commercial_brief import load_commercial, money
from .leadership_brief import compare
from .historical_risk import compare_high_priority
from .historical_analyst import history_answer
from .overview_supplements import attach
from .salesforce_activity_snapshot import render as render_activity
from .salesforce_creation_cohorts import render as render_creation

PERIODS={"current_month_remaining":"Remaining calendar month",
         "next_90_days":"Next 90 days (day 0–89)","past_due":"Overdue"}
MISSING=["Opportunity creation events / newly created pipeline",
         "Meetings, proposals, attendance and activity conversion",
         "Period-specific booked revenue and sales targets",
         "Employer-defined New Business, territories and named rep assignments",
         "Stage age and intermediate opportunity field history"]

def build(analyst,history=None):
    opp=analyst.opportunities if isinstance(analyst,CommercialWorkspace) else analyst
    queries={}
    def run(key,query):
        r=analyst.query(query)
        if r["status"]!="ok":
            raise ValueError("Report query failed: "+key)
        queries[key]=r
        return r["metrics"]
    def breakdown(field,metric,stem,filters=None,values=None):
        groups={}
        for i,value in enumerate(opp.allowed[field] if values is None else values):
            groups[value]=run(f"{stem}_{i}",{"metric":metric,field:value,**(filters or {})})
        return groups
    opened=run("open",{"metric":"open_pipeline"})
    weighted=run("weighted",{"metric":"weighted_pipeline"})
    risk=run("high_priority",{"metric":"review_queue","priority":"high"})
    missing=run("missing_next_step",{"metric":"open_pipeline","next_step":"missing"})
    periods={p:run("period_"+p,{"metric":"open_pipeline","period":p}) for p in PERIODS}
    forecast={p:breakdown("forecast_category","open_pipeline","forecast_"+p,{"period":p},["Commit","Best Case"]) for p in ("current_month_remaining","next_90_days")}
    markets=breakdown("market","open_pipeline","market_open")
    market_weighted=breakdown("market","weighted_pipeline","market_weighted")
    owners=breakdown("owner_id","open_pipeline","owner_open")
    owner_weighted=breakdown("owner_id","weighted_pipeline","owner_weighted")
    for groups in (markets,owners):
        if (sum(v["amount_minor_units"] for v in groups.values())!=opened["amount_minor_units"]
                or sum(v["count"] for v in groups.values())!=opened["count"]):
            raise ValueError("Report group reconciliation failed")
    for groups in (market_weighted,owner_weighted):
        if (sum(v["count"] for v in groups.values())!=opened["count"]
                or sum(v["probability_covered_count"] for v in groups.values())!=weighted["probability_covered_count"]):
            raise ValueError("Report probability coverage reconciliation failed")
    leads=None
    lead_date=None
    if isinstance(analyst,CommercialWorkspace):
        lead_date=analyst.leads.day.isoformat()
        leads=run("leads",{"metric":"lead_conversion"})
        lead_groups={}
        for i,country in enumerate(analyst.leads.allowed["lead_country"]):
            lead_groups[country]=run(f"lead_country_{i}",{"metric":"lead_conversion","lead_country":country})
        for key in ("leads","converted_leads","leads_linked_to_opportunity"):
            if sum(m[key] for m in lead_groups.values())!=leads[key]:
                raise ValueError("Lead group reconciliation failed")
    else:
        lead_groups={}
    movement=None
    if history is not None:
        m=history["movement"]
        if (m["current_date"]!=opp.day.isoformat() or m["currency"]!=opp.currency
                or m["closing_pipeline_cents"]!=opened["amount_minor_units"]):
            raise ValueError("Report history does not match current opportunity totals")
        movement=history_answer(opp,history)
        movement["fixed_month_forecast"]={"month":history["target_month"],**history["commit_best_case"]}
    return {"schema_version":1,"source":"verified synthetic Salesforce captures",
            "opportunity_date":opp.day.isoformat(),"lead_date":lead_date,"currency":opp.currency,
            "open":opened,"weighted":weighted,"high_priority":risk,"missing_next_step":missing,
            "periods":periods,"forecast":forecast,"markets":markets,"market_weighted":market_weighted,
            "owners":owners,"owner_weighted":owner_weighted,"leads":leads,"lead_groups":lead_groups,
            "history":movement,"unavailable_metrics":MISSING.copy(),"query_evidence":queries}

def render(report):
    r=report
    def cash(v):
        return "Unavailable" if v is None else money(v,r["currency"])
    def pct(v):
        return "Unavailable" if v is None else str(v)+"%"
    def safe(value):
        return str(value).replace("|","/").replace("\r"," ").replace("\n"," ")
    def group_table(groups,weighted):
        rows=["| Group | Open deals | Open value | Weighted value |","|---|---:|---:|---:|"]
        for k,v in sorted(groups.items(),key=lambda x:(-x[1]["amount_minor_units"],x[0])):
            rows.append(f"| {safe(k)} | {v['count']} | {cash(v['amount_minor_units'])} | {cash(weighted[k]['weighted_minor_units'])} |")
        return rows
    def row(label,m):
        return f"| {label} | {m['count']} | {cash(m['amount_minor_units'])} |"
    lines=["# Commercial Sales Overview","",
           "**Synthetic portfolio demonstration — not company reporting.**",
           f"Opportunity capture: {r['opportunity_date']} (GST) · {r['currency']}",
           f"Lead capture: {r['lead_date'] or 'Unavailable'}"+(" (GST)" if r["lead_date"] else ""), "",
           "## Executive snapshot","",
           f"- Open pipeline: {cash(r['open']['amount_minor_units'])} across {r['open']['count']} opportunities.",
           f"- CRM-weighted pipeline: {cash(r['weighted']['weighted_minor_units'])}; probability coverage {r['weighted']['probability_covered_count']}/{r['open']['count']}. Not a calibrated forecast.",
           f"- High-priority review: {r['high_priority']['count']} opportunities, {cash(r['high_priority']['amount_minor_units'])} affected open value.",
           f"- Missing recorded next step: {r['missing_next_step']['count']} opportunities, {cash(r['missing_next_step']['amount_minor_units'])}. Not proof of inactivity.","",
           "## Close-date outlook","","| Period | Deals | Open pipeline |","|---|---:|---:|"]
    lines.extend(row(label,r["periods"][p]) for p,label in PERIODS.items())
    lines.extend(["","Periods overlap; do not add their values. Remaining month excludes overdue deals.","",
                  "## Commit and Best Case","","| Close-date scope | Category | Deals | Value |","|---|---|---:|---:|"])
    for p,groups in r["forecast"].items():
        for category,m in groups.items():
            lines.append(f"| {PERIODS[p]} | {category} | {m['count']} | {cash(m['amount_minor_units'])} |")
    lines.extend(["","## Pipeline by billing country",""]+group_table(r["markets"],r["market_weighted"]))
    lines.extend(["","## Pipeline by owner ID",""]+group_table(r["owners"],r["owner_weighted"]))
    lines.extend(["","## Lead intelligence",""])
    if r["leads"] is None:
        lines.append("Unavailable: no verified lead capture supplied.")
    else:
        m=r["leads"]
        lines.extend([f"- Captured leads: {m['leads']}; converted {m['converted_leads']} ({pct(m['lead_conversion_pct'])}); opportunity-linked {m['leads_linked_to_opportunity']} ({pct(m['lead_to_opportunity_pct'])}).",
                      "- All captured creation dates, status observed at capture; no record-level link to open pipeline implied.","",
                      "| Lead country | Leads | Converted | Conversion | Linked to opportunity |","|---|---:|---:|---:|---:|"])
        for country,g in sorted(r["lead_groups"].items()):
            lines.append(f"| {safe(country)} | {g['leads']} | {g['converted_leads']} | {pct(g['lead_conversion_pct'])} | {g['leads_linked_to_opportunity']} |")
    lines.extend(["","## Historical movement",""])
    if r["history"] is None:
        lines.append("Unavailable: no comparable earlier opportunity capture supplied.")
    else:
        h=r["history"]["history"]
        lines.extend([f"{h['previous_date']} to {h['current_date']} (GST), {h['days']} days; not necessarily a calendar week.",
                      r["history"]["answer"],"",
                      "| Movement | Records | Change |","|---|---:|---:|"])
        for m in h["rows"]:
            lines.append(f"| {m['label']} | {m['count']} | {m['change']} |")
        forecast=r["history"]["fixed_month_forecast"]
        lines.extend(["",f"Fixed-month Commit + Best Case ({forecast['month']}, including overdue close dates in that month): {cash(forecast['opening_minor_units'])} to {cash(forecast['closing_minor_units'])}; net {cash(forecast['delta_minor_units'])}.",
                      f"Observed later close dates: {len(h['close_date_pushes'])}; of those, {sum(x['crossed_month'] for x in h['close_date_pushes'])} crossed a calendar month.",
                      f"Observed open-to-won transitions: {sum(x['status']=='won' for x in h['observed_closures'])}; open-to-lost transitions: {sum(x['status']=='lost' for x in h['observed_closures'])}."])
        if h.get("review_change"):
            lines.extend(["",h["review_change"]["summary"],h["review_change"]["limitation"]])
        else:
            lines.extend(["","High-priority movement unavailable: comparable advanced fields not supplied."])
        lines.extend(["","Historical methodology:",""]+["- "+x for x in r["history"]["limitations"]])
    supplements=r.get("supplements",{})
    if supplements:
        lines.extend(["","## Supplementary capture dates and scope","",
                      "These independently captured datasets are not an atomic snapshot. Same personal synthetic org is operator-confirmed; visibility and identity across captures are not independently established.",
                      "Opportunity and lead figures retain their original dates. Supplementary metrics are not joined to them or treated as same-date reconciliations. Historical movement methodology above applies to the endpoint comparison only."])
        for kind,renderer in (("activity",render_activity),("creation",render_creation)):
            if kind in supplements:
                packet=supplements[kind]
                lines.extend(["",f"Independent source audit: {packet['independent_checks']} checks passed.",""])
                lines.extend("#"+line if line.startswith("#") else line for line in renderer(packet["report"]).splitlines())
    lines.extend(["","## Management review","",
                  "- Review high-priority records, confirm overdue close dates and recorded next steps.",
                  "- Review Commit/Best Case close dates with owners; do not interpret weighted pipeline as booked revenue.",
                  "- Owner IDs and billing countries are capture attributes, not employer-defined sales territories.","",
                  "## Unavailable metrics",""]+["- "+x+": unavailable from these captures." for x in r["unavailable_metrics"]])
    lines.extend(["","## Evidence and reconciliation","",
                  "Country and owner open-value/count totals and probability coverage reconcile to full opportunity capture. Lead group counts reconcile when supplied.",
                  "Individually rounded weighted groups may differ from the rounded portfolio total.",
                  "All underlying query scopes, metrics and evidence are in sales_overview.json. No AI arithmetic, external services or CRM writes.",""])
    return "\n".join(lines)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot",type=Path)
    p.add_argument("--previous-snapshot",type=Path)
    p.add_argument("--confirm-comparable-captures",action="store_true")
    p.add_argument("--lead-snapshot",type=Path)
    p.add_argument("--activity-capture",type=Path)
    p.add_argument("--creation-capture",type=Path)
    p.add_argument("--confirm-same-dev-org",action="store_true")
    p.add_argument("--output",type=Path,required=True,help="New local output directory; will not overwrite")
    a=p.parse_args()
    if bool(a.previous_snapshot)!=a.confirm_comparable_captures:
        p.error("Use previous snapshot and comparable-captures confirmation together")
    try:
        opp=Analyst.from_snapshot(a.snapshot)
        history=None
        if a.previous_snapshot:
            previous=load_commercial(a.previous_snapshot)
            history=compare(previous,load_commercial(a.snapshot),source="synthetic_salesforce_captures")
            if "advanced_fields_sha256" in previous[0]:
                history["review_change"]=compare_high_priority(Analyst.from_snapshot(a.previous_snapshot),opp)
        analyst=CommercialWorkspace(opp,LeadAnalyst.from_snapshot(a.lead_snapshot)) if a.lead_snapshot else opp
        result=attach(build(analyst,history),activity=a.activity_capture,creation=a.creation_capture,confirmed=a.confirm_same_dev_org)
        md=render(result)
        payload=json.dumps(result,indent=2)+"\n"
        a.output.mkdir(parents=True,exist_ok=False)
        (a.output/"sales_overview.md").write_text(md,encoding="utf-8")
        (a.output/"sales_overview.json").write_text(payload,encoding="utf-8")
        print(md)
        print("Saved local report and evidence:",a.output.resolve())
        return 0
    except (ValueError,OSError,KeyError,TypeError,ArithmeticError,AttributeError):
        print("Sales overview failed: verify captures, report scope and new output directory.")
        return 1

if __name__=="__main__":
    raise SystemExit(main())
