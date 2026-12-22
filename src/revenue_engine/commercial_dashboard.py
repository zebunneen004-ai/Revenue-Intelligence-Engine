"""Create a local interactive commercial dashboard from a verified snapshot."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path

from .commercial_brief import load_commercial, verified_bytes, money, percent
from .advanced_commercial import calculate
from .executive_insights import generate


def dashboard_payload(manifest, summary, details, advanced=None):
    as_of = date.fromisoformat(manifest["as_of"])
    opened = []
    for row in details:
        if row["status"] != "open":
            continue
        days = (row["close_date"] - as_of).days
        opened.append({
            "id": row["opportunity_id"],
            "market": row["market"], "stage": row["stage"],
            "category": row["forecast_category"], "type": row["opportunity_type"],
            "owner": row["owner_id"], "close": row["close_date"].isoformat(),
            "days": days, "minor": str(row["amount_minor_units"]),
        })
    if sum(int(r["minor"]) for r in opened) != summary["open_pipeline_minor_units"]:
        raise ValueError("Dashboard pipeline does not reconcile")
    insights = generate(manifest, summary, details)
    analysis = None
    if advanced is not None:
        analysis = calculate(manifest, summary, details, advanced)
        total = analysis["open"]["amount_minor_units"]
        cb = analysis["commit_plus_best_case"]["amount_minor_units"]
        cur = manifest["currency"]
        flags = analysis["review_indicators"]
        new_findings = []
        for key, title, action in (
            ("commit_best_case_missing_next_step", "Commit and Best Case follow-up", "Prioritise these opportunities and ask owners to record the next agreed action."),
            ("missing_next_step", "Missing next steps", "Confirm the next agreed action with opportunity owners; a blank field does not establish inactivity."),
            ("top_five_open_deals", "Largest-deal exposure", "Review dependencies and closing expectations for the largest open deals.")):
            g = flags[key]
            if not g["count"]:
                continue
            value = g["amount_minor_units"]
            share = percent(value, total)
            context = (f" They represent {percent(value, cb)} of Commit + Best Case value."
                       if key == "commit_best_case_missing_next_step" else f" They represent {share} of open pipeline.")
            finding = (f"{g['count']} Commit or Best Case opportunities worth {money(value, cur)} have no recorded next step."
                       if key == "commit_best_case_missing_next_step" else
                       f"{g['count']} open opportunities worth {money(value, cur)} have no recorded next step."
                       if key == "missing_next_step" else
                       f"The {g['count']} largest open opportunities total {money(value, cur)}.")
            new_findings.append(dict(code=key, title=title, kind="review", finding=finding+context,
                recommended_action=action, open_deals=g["count"], amount_minor_units=value,
                share_of_open_pipeline=share, opportunity_ids=g["opportunity_ids"]))
        insights["findings"] = new_findings + insights["findings"]
        # Preserve exact amounts for the browser, including nested groups.
        def serialize(value):
            if isinstance(value, dict):
                return {k: str(v) if k.endswith("minor_units") and v is not None else serialize(v)
                        for k,v in value.items()}
            if isinstance(value, list):
                return [serialize(v) for v in value]
            return value
        analysis = serialize(analysis)
    # Keep exact monetary values as strings across the JS boundary.
    for item in insights["findings"]:
        item["amount_minor_units"] = str(item["amount_minor_units"])
    insights["open_pipeline_minor_units"] = str(insights["open_pipeline_minor_units"])
    return {"advanced": analysis, "insights": insights, "as_of": as_of.isoformat(), "currency": manifest["currency"],
            "records": manifest["records"], "accounts": summary["accounts"],
            "open_rows": opened,
            "closed_counts": {s: summary["status_counts"][s] for s in ("won", "lost")}}


def render_dashboard(payload):
    # Never allow record text to terminate the inert JSON script element.
    data = json.dumps(payload, ensure_ascii=True).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return HTML.replace("__PAYLOAD__", data, 1)


HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Revenue Intelligence | Commercial review</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f1f5f9;color:#18283a;font:15px/1.55 system-ui,sans-serif}
header{background:#122d47;color:white;padding:32px max(24px,calc((100vw - 1220px)/2))}
header h1{font-size:30px;margin:0 0 4px;letter-spacing:-.6px}header p{margin:0;color:#c7d6e4}
main{max-width:1260px;margin:auto;padding:24px}
.eyebrow{font-size:11px;font-weight:700;letter-spacing:1.5px;text-transform:uppercase;color:#86d9d0}
.notice{padding:12px 16px;border-left:3px solid #0d9488;background:white;margin-bottom:18px}
.panel,.kpi{background:white;border:1px solid #dbe4ed;border-radius:12px;padding:18px}
.filters,.kpis{display:grid;gap:12px;grid-template-columns:repeat(4,minmax(0,1fr));margin-bottom:16px}
label{display:block;color:#43566b;font-size:12px;font-weight:650}
select,button{width:100%;padding:9px;margin-top:5px;background:white;border:1px solid #c5d1df;border-radius:6px;color:#18283a;font:inherit}
button{background:#173c57;color:white;cursor:pointer}
.kpi strong{display:block;font-size:clamp(18px,2vw,26px);letter-spacing:-.5px;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.muted,small{color:#576b7d}.columns{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:16px}
h2{font-size:17px;margin:0 0 12px}h3{font-size:14px;margin:12px 0 4px}
.bar{height:9px;background:#e5edf2;border-radius:5px;overflow:hidden;margin:4px 0 12px}
.fill{height:100%;background:#16877f;border-radius:5px}.barlabel{display:flex;justify-content:space-between;gap:8px;font-size:13px}
.tablewrap{overflow:auto;max-height:440px}table{border-collapse:collapse;width:100%;font-size:13px}
th,td{text-align:left;border-bottom:1px solid #e5edf2;padding:9px;white-space:nowrap}
th{position:sticky;top:0;background:#edf3f8}td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.insights{margin-bottom:16px}.finding{border-top:1px solid #e5edf2;padding:16px 0}.finding:last-child{padding-bottom:0}
.finding h3{margin:0 0 4px;font-size:16px}.finding p{margin:6px 0}.finding details{margin-top:10px}
summary{cursor:pointer;color:#125c69;font-weight:650}summary:focus-visible{outline:2px solid #125c69}
.finding .tablewrap{max-height:250px;margin-top:8px}.evidence-meta{font-size:15px;color:#18283a;background:#edf3f8;padding:10px;border-radius:6px}
.advanced-panel{margin-bottom:16px}.advanced-panel .kpis{margin-top:12px}.advanced-panel .tablewrap{max-height:none}.advanced-panel h3{margin-top:18px}
footer{padding:16px 0;font-size:12px;color:#576b7d}
@media(max-width:850px){.filters,.kpis{grid-template-columns:1fr 1fr}.columns{grid-template-columns:1fr}main{padding:16px}}
</style></head><body>
<header><div class="eyebrow">Revenue Intelligence Engine / V2</div><h1>Commercial review</h1><p id="subtitle"></p></header>
<main><div class="notice"><strong>Synthetic Salesforce demonstration.</strong> Local, read-only snapshot. Open pipeline is not a revenue forecast. No external services are contacted.</div>
<section class="panel advanced-panel" id="advancedPanel" aria-label="Full snapshot advanced commercial analytics">
<h2>Commercial intelligence</h2><p class="muted">Full snapshot · unaffected by filters below.</p>
<div id="advancedContent"></div></section>
<section class="panel insights" aria-label="Full snapshot executive highlights">
<h2>Executive highlights</h2><p class="muted">Full snapshot · unaffected by the filters below. Suggested actions are for review; findings may overlap.</p>
<div id="insights"></div><details><summary>What is not assessed in this snapshot</summary><ul id="unavailable"></ul></details>
</section>
<section class="panel filters" aria-label="Filter open opportunities">
<div><label for="market">Billing country</label><select id="market"></select></div>
<div><label for="stage">Sales stage</label><select id="stage"></select></div>
<div><label for="category">Forecast category</label><select id="category"></select></div>
<div><label for="type">Opportunity type</label><select id="type"></select></div>
</section>
<section class="kpis" aria-label="Filtered open pipeline metrics">
<div class="kpi"><small>Open pipeline</small><strong id="pipeline"></strong><small>Unweighted deal value</small></div>
<div class="kpi"><small>Open opportunities</small><strong id="count"></strong><small>Matching selected filters</small></div>
<div class="kpi"><small>Due in 0–60 days</small><strong id="near"></strong><small id="nearCount"></small></div>
<div class="kpi"><small>Missing opportunity type</small><strong id="missing"></strong><small id="missingValue"></small></div>
</section>
<div class="columns"><section class="panel"><h2>Open pipeline by billing country</h2><div id="markets"></div></section>
<section class="panel"><h2>Open pipeline by stage</h2><div id="stages"></div></section></div>
<div class="columns"><section class="panel"><h2>Review priorities (filtered)</h2><div id="risks"></div><small>Flags are review signals, not estimated losses.</small></section>
<section class="panel"><h2>Capture context (not filtered)</h2><div id="context"></div><small>Win rate covers all captured closed records, not a period-specific cohort.</small><button id="reset">Reset filters</button></section></div>
<section class="panel"><h2>Opportunity evidence</h2><p class="muted">Filtered open records, largest amount first. IDs are local synthetic CRM identifiers.</p>
<div class="tablewrap"><table><thead><tr><th>Opportunity ID</th><th>Country</th><th>Stage</th><th>Category</th><th>Type</th><th>Close date</th><th class="num">Amount</th></tr></thead><tbody id="rows"></tbody></table></div></section>
<footer>Snapshot file hashes and opportunity totals were checked before generation. Billing country is not sales territory. Visibility depends on the integration user; this is not proof of organization-wide completeness. No live trend is inferred from a single reporting date.</footer></main>
<script type="application/json" id="payload">__PAYLOAD__</script>
<script>
"use strict";
const data=JSON.parse(document.getElementById("payload").textContent);
const el=id=>document.getElementById(id);
const fields=["market","stage","category","type"];
const text=(id,value)=>{el(id).textContent=value};
const sum=rows=>rows.reduce((a,r)=>a+BigInt(r.minor),0n);
const money=n=>data.currency+" "+(n/100n).toLocaleString("en-US")+"."+String(n%100n).padStart(2,"0");
function append(parent,tag,value,cls){const x=document.createElement(tag);if(cls)x.className=cls;if(value!==undefined)x.textContent=value;parent.appendChild(x);return x}
function bars(id,rows,field){
  const root=el(id);root.replaceChildren();const groups=new Map();
  for(const r of rows)groups.set(r[field],(groups.get(r[field])||0n)+BigInt(r.minor));
  const sorted=[...groups].sort((a,b)=>a[1]===b[1]?a[0].localeCompare(b[0]):a[1]>b[1]?-1:1);
  if(!sorted.length){append(root,"p","No matching opportunities.","muted");return}
  const max=sorted[0][1];
  for(const [label,value] of sorted){
    const line=append(root,"div",undefined,"barlabel");append(line,"span",label);append(line,"strong",money(value));
    const bar=append(root,"div",undefined,"bar");const fill=append(bar,"div",undefined,"fill");
    fill.style.width=(max?Number(value*10000n/max)/100:0)+"%";
  }
}
for(const field of fields){
  const select=el(field);append(select,"option","All").value="";
  for(const label of [...new Set(data.open_rows.map(r=>r[field]))].sort())append(select,"option",label).value=label;
  select.addEventListener("change",render);
}
function render(){
  const rows=data.open_rows.filter(r=>fields.every(f=>!el(f).value||r[f]===el(f).value));
  const near=rows.filter(r=>r.days>=0&&r.days<=60), missing=rows.filter(r=>r.type==="(Not set)"), overdue=rows.filter(r=>r.days<0);
  text("pipeline",money(sum(rows)));text("count",rows.length);
  text("near",money(sum(near)));text("nearCount",near.length+" deals scheduled");
  text("missing",rows.length?missing.length+" / "+rows.length:"N/A");text("missingValue",rows.length?money(sum(missing))+" affected":"No matching opportunities");
  bars("markets",rows,"market");bars("stages",rows,"stage");
  const risks=el("risks");risks.replaceChildren();
  if(!rows.length){append(risks,"p","No matching opportunities to review.","muted");}
  else {
  append(risks,"p",missing.length+" open deals lack an opportunity type. Confirm classifications before New Business reporting.");
  append(risks,"p",overdue.length+" open deals have a past close date ("+money(sum(overdue))+"). Review dates.");
  append(risks,"p",new Set(rows.map(r=>r.owner)).size+" distinct owner IDs; "+new Set(rows.map(r=>r.category)).size+" forecast categories in the selection.");
  }
  const body=el("rows");body.replaceChildren();
  const sorted=rows.slice().sort((a,b)=>BigInt(a.minor)===BigInt(b.minor)?a.id.localeCompare(b.id):BigInt(a.minor)>BigInt(b.minor)?-1:1);
  for(const r of sorted){const tr=append(body,"tr");for(const f of ["id","market","stage","category","type","close"])append(tr,"td",r[f]);append(tr,"td",money(BigInt(r.minor)),"num")}
  if(!rows.length){const tr=append(body,"tr");append(tr,"td","No matching opportunities.").colSpan=7}
}
function renderInsights(){
  const root=el("insights"), byId=new Map(data.open_rows.map(r=>[r.id,r]));
  for(const item of data.insights.findings){
    const article=append(root,"article",undefined,"finding");
    append(article,"h3",item.title);append(article,"p",item.finding);
    const action=append(article,"p");append(action,"strong","Suggested action: ");append(action,"span",item.recommended_action);
    const disclosure=append(article,"details");append(disclosure,"summary","View evidence · "+item.open_deals+" opportunities");
    const rows=item.opportunity_ids.map(id=>byId.get(id));
    if(rows.some(r=>!r)||rows.length!==item.open_deals||sum(rows)!==BigInt(item.amount_minor_units)){
      append(disclosure,"p","Evidence could not be reconciled.");continue;
    }
    const impact=append(disclosure,"p",undefined,"evidence-meta");
    append(impact,"strong","Affected open pipeline: "+money(sum(rows)));
    append(impact,"span"," · "+item.share_of_open_pipeline+" of full snapshot.");
    const wrap=append(disclosure,"div",undefined,"tablewrap");
    const table=append(wrap,"table"), head=append(append(table,"thead"),"tr");
    for(const label of ["Opportunity ID","Billing country","Stage","Close date","Amount"])append(head,"th",label);
    const body=append(table,"tbody");
    for(const r of rows.slice().sort((a,b)=>BigInt(a.minor)===BigInt(b.minor)?a.id.localeCompare(b.id):BigInt(a.minor)>BigInt(b.minor)?-1:1)){
      const tr=append(body,"tr");for(const f of ["id","market","stage","close"])append(tr,"td",r[f]);
      append(tr,"td",money(BigInt(r.minor)),"num");
    }
  }
  if(!data.insights.findings.length)append(root,"p","No executive findings for the captured open population.");
  for(const note of data.insights.unavailable)append(el("unavailable"),"li",note);
}
function renderAdvanced(){
  const a=data.advanced, root=el("advancedContent");
  if(!a){append(root,"p","Advanced fields were not captured in this snapshot. Weighted pipeline and closing focus are unavailable.","muted");return}
  const amount=g=>money(BigInt(g.amount_minor_units));
  const weighted=g=>g.weighted_minor_units===null?"N/A":money(BigInt(g.weighted_minor_units));
  const grid=append(root,"div",undefined,"kpis");
  for(const [label,value,note] of [
    ["Open pipeline",amount(a.open),a.open.count+" opportunities"],
    ["Weighted pipeline",weighted(a.open),a.open.probability_covered_count+" of "+a.open.count+" with recorded probability"],
    ["Commit + Best Case",amount(a.commit_plus_best_case),a.commit_plus_best_case.count+" opportunities"],
    ["Next 90 days",amount(a.focus_periods.next_90_days_including_today.total),a.focus_periods.next_90_days_including_today.total.count+" opportunities"]]){
    const box=append(grid,"div",undefined,"kpi");append(box,"small",label);append(box,"strong",value);append(box,"small",note);
  }
  function table(title,headers,rows){
    append(root,"h3",title);
    const table=append(append(root,"div",undefined,"tablewrap"),"table");
    const head=append(append(table,"thead"),"tr");
    headers.forEach(x=>append(head,"th",x));
    const body=append(table,"tbody");
    for(const row of rows){const tr=append(body,"tr");row.forEach(x=>append(tr,"td",String(x)))}
  }
  const groupRows=groups=>Object.entries(groups).map(([name,g])=>[name,g.count,amount(g),weighted(g)]);
  table("Forecast composition",["Category","Deals","Open pipeline","Weighted"],groupRows(a.forecast_categories));
  const names={current_month_remaining:"Current month remaining",next_calendar_month:"Next calendar month",next_90_days_including_today:"Next 90 days (today to day 89)"};
  table("Closing focus",["Period","Deals","Open pipeline","Commit","Best Case","Weighted"],
    Object.entries(a.focus_periods).map(([k,v])=>[names[k],v.total.count,amount(v.total),amount(v.forecast_categories.Commit),amount(v.forecast_categories["Best Case"]),weighted(v.total)]));
  append(root,"p","Focus periods overlap. Do not sum them. Weighted pipeline uses recorded CRM probabilities, not a calibrated revenue forecast.","muted");
  table("Business classification",["Opportunity type","Deals","Open pipeline","Weighted"],groupRows(a.opportunity_types));
  const disclosure=append(root,"details");append(disclosure,"summary","Calculation definitions and limitations");
  const list=append(disclosure,"ul");a.limitations.forEach(x=>append(list,"li",x));
}
renderAdvanced();
renderInsights();
text("subtitle","Reporting date "+data.as_of+" (GST) · "+data.currency+" · Saved snapshot");
const ctx=el("context"), won=data.closed_counts.won,lost=data.closed_counts.lost;
append(ctx,"p",data.accounts+" captured accounts · "+data.records+" opportunities across all statuses.");
append(ctx,"p",won+" won · "+lost+" lost · Closed-deal win rate: "+(won+lost?(100*won/(won+lost)).toFixed(1)+"%":"N/A"));
el("reset").addEventListener("click",()=>{for(const f of fields)el(f).value="";render()});
render();
</script></body></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    try:
        manifest, summary, details = load_commercial(args.snapshot)
        advanced = None
        if "advanced_fields_sha256" in manifest:
            advanced = json.loads(verified_bytes(args.snapshot, "advanced_fields.json", manifest, "advanced_fields_sha256"))
        payload = dashboard_payload(manifest, summary, details, advanced)
        path = args.snapshot / "commercial_dashboard.html"
        path.write_text(render_dashboard(payload), encoding="utf-8")
        print("PASS — dashboard generated:", path.resolve())
        return 0
    except (ValueError, OSError, KeyError, TypeError, ArithmeticError):
        print("Dashboard failed: missing or unreconciled commercial snapshot.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
