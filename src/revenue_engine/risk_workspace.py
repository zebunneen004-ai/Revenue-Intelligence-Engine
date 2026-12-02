"""Offline interactive risk review workspace, backed by a reconciled result."""
from __future__ import annotations

import json

from .commercial_risk import ACTIONS, PRIORITIES


def workspace_payload(result):
    rows = result["queue"]
    ids = [r["opportunity_id"] for r in rows]
    total = sum(r["amount_minor_units"] for r in rows)
    population = result["review_population"]
    if (len(set(ids)) != len(ids) or sorted(ids) != population["opportunity_ids"]
            or len(rows) != population["count"] or total != population["amount_minor_units"]):
        raise ValueError("Review workspace population does not reconcile")
    for priority in PRIORITIES:
        selected = [r for r in rows if r["priority"] == priority]
        expected = result["priority_breakdown"][priority]
        if (len(selected) != expected["count"] or
                sum(r["amount_minor_units"] for r in selected) != expected["amount_minor_units"] or
                sorted(r["opportunity_id"] for r in selected) != expected["opportunity_ids"]):
            raise ValueError("Review workspace priority does not reconcile")
    if sum(result["priority_breakdown"][p]["count"] for p in PRIORITIES) != len(rows):
        raise ValueError("Unexpected priority")
    # Use strings for all financial amounts so JavaScript can use exact BigInt sums.
    def convert(value):
        if isinstance(value, dict):
            return {k: str(v) if k.endswith("minor_units") and v is not None else convert(v)
                    for k, v in value.items()}
        if isinstance(value, list):
            return [convert(v) for v in value]
        return value
    return convert(result)


def render_workspace(result):
    payload = json.dumps(workspace_payload(result), ensure_ascii=True)
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return HTML.replace("__PAYLOAD__", payload, 1)


HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Revenue Intelligence | Commercial review queue</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f1f5f9;color:#18283a;font:15px/1.55 system-ui,sans-serif}header{background:#122d47;color:white;padding:30px max(24px,calc((100vw - 1220px)/2))}header h1{margin:4px 0;font-size:29px}header p{margin:0;color:#d4e2ef}main{max-width:1260px;margin:auto;padding:24px}
.panel,.metric{background:white;border:1px solid #dbe4ed;border-radius:12px;padding:18px;margin-bottom:16px}.notice{background:white;border-left:4px solid #16877f;padding:12px 16px;margin-bottom:18px}.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.metric strong{display:block;font-size:clamp(17px,2vw,25px);overflow-wrap:anywhere}.metric p,small,.muted{font-size:13px;color:#576b7d}.metric p{margin:5px 0}h2{font-size:19px;margin:0 0 12px}label{display:block;font-weight:650;font-size:13px}select,button{font:inherit;width:100%;padding:8px;margin-top:5px;border:1px solid #c5d1df;border-radius:6px;background:white;color:#18283a}button{cursor:pointer;background:#173c57;color:white}button:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid #267e90;outline-offset:2px}.filters{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px}.impact{background:#edf3f8;padding:13px;border-radius:7px;margin:14px 0}.impact strong{font-size:21px}.tablewrap{overflow:auto;max-height:620px}table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:10px;border-bottom:1px solid #e5edf2;text-align:left;vertical-align:top}th{position:sticky;top:0;background:#edf3f8}td.num{white-space:nowrap;font-weight:650;text-align:right}.priority{font-weight:700;text-transform:capitalize}.high{color:#a32531}.medium{color:#875810}.routine{color:#43566b}summary{font-weight:650;cursor:pointer;color:#125c69}details{margin:8px 0}ul{padding-left:22px}footer{font-size:12px;color:#576b7d}
@media(max-width:850px){.grid,.filters{grid-template-columns:1fr 1fr}main{padding:14px}}
@media(max-width:480px){.grid,.filters{grid-template-columns:1fr}}
</style></head><body><header><small style="color:#b7d9d6">Revenue Intelligence Engine / V2</small><h1>Commercial review queue</h1><p id="subtitle"></p></header><main>
<div class="notice"><strong>Synthetic Salesforce capture.</strong> Proposed review rules, not probabilities of loss. All records remain in reported pipeline.</div>
<div class="grid" id="metrics" aria-label="Full snapshot review summary"></div>
<section class="panel"><h2>Opportunity review</h2><p class="muted">Filter the unique flagged population. Each record appears once; flags may overlap. High priority first, then largest amount.</p>
<div class="filters"><div><label for="priority">Priority</label><select id="priority"></select></div><div><label for="flag">Review flag</label><select id="flag"></select></div><div><label for="market">Billing country</label><select id="market"></select></div><div><label for="owner">Owner ID</label><select id="owner"></select></div><div><label for="reset">Clear selection</label><button id="reset">Reset filters</button></div></div>
<div class="impact" aria-live="polite"><strong id="affected"></strong><div id="coverage"></div></div>
<div class="tablewrap"><table><thead><tr><th>Priority</th><th>Opportunity ID</th><th>Country / owner</th><th>Forecast category</th><th>Close date</th><th>Open amount</th><th>Review flags and suggested actions</th></tr></thead><tbody id="queue"></tbody></table></div></section>
<section class="panel"><h2>Possible duplicate screening</h2><p class="muted">Full snapshot · exact account, owner, positive amount and closing date matches only. Product and contact identities unavailable.</p><div id="duplicates"></div></section>
<section class="panel"><h2>Owner action summary</h2><div id="owners"></div></section>
<section class="panel"><details><summary>Definitions and limitations</summary><ul id="limitations"></ul></details></section>
<footer>Offline review workspace. No CRM modifications, external services or AI calls. Billing country is not assigned sales territory.</footer>
</main><script type="application/json" id="payload">__PAYLOAD__</script><script>
"use strict";
const data=JSON.parse(document.getElementById("payload").textContent);
const el=id=>document.getElementById(id);
function add(parent,tag,value,cls){const n=document.createElement(tag);if(value!==undefined)n.textContent=value;if(cls)n.className=cls;parent.appendChild(n);return n}
const money=v=>{const n=BigInt(v);return data.currency+" "+(n/100n).toLocaleString("en-US")+"."+String(n%100n).padStart(2,"0")};
const sum=rows=>rows.reduce((a,r)=>a+BigInt(r.amount_minor_units),0n);
const pct=(a,b)=>b===0n?"N/A":(Number((a*1000n+b/2n)/b)/10).toFixed(1)+"%";
const labels={past_due:"Past-due closing date",missing_next_step:"Missing next step",unclassified:"Unclassified opportunity",possible_duplicate:"Possible duplicate"};
const title=p=>p.charAt(0).toUpperCase()+p.slice(1);
el("subtitle").textContent="Reporting date "+data.as_of+" (GST) · "+data.currency+" · Saved snapshot";
function metric(label,group){const n=add(el("metrics"),"div",undefined,"metric");add(n,"small",label);add(n,"strong",money(group.amount_minor_units));add(n,"p",group.count+" opportunities")}
metric("Unique flagged pipeline",data.review_population);
for(const p of ["high","medium","routine"])metric(title(p)+" priority",data.priority_breakdown[p]);
function options(id,values,display){const select=el(id);add(select,"option","All").value="";for(const v of values)add(select,"option",display(v)).value=v;select.addEventListener("change",render)}
options("priority",["high","medium","routine"],title);
options("flag",Object.keys(labels),v=>labels[v]);
options("market",[...new Set(data.queue.map(r=>r.market))].sort(),v=>v);
options("owner",[...new Set(data.queue.map(r=>r.owner_id))].sort(),v=>v);
function render(){
 const rows=data.queue.filter(r=>(!el("priority").value||r.priority===el("priority").value)&&(!el("flag").value||r.flags.includes(el("flag").value))&&(!el("market").value||r.market===el("market").value)&&(!el("owner").value||r.owner_id===el("owner").value));
 const total=sum(rows);el("affected").textContent="Affected open pipeline: "+money(total);
 el("coverage").textContent=rows.length+" unique matching opportunities · "+pct(total,BigInt(data.open.amount_minor_units))+" of full open pipeline";
 const body=el("queue");body.replaceChildren();
 for(const r of rows){const tr=add(body,"tr");add(tr,"td",r.priority,"priority "+r.priority);add(tr,"td",r.opportunity_id);
 const who=add(tr,"td",r.market);add(who,"div",r.owner_id,"muted");add(tr,"td",r.forecast_category);
 const close=add(tr,"td",r.close_date);add(close,"div",r.days_until_close<0?Math.abs(r.days_until_close)+" days overdue":r.days_until_close+" days until close","muted");
 add(tr,"td",money(r.amount_minor_units),"num");
 const td=add(tr,"td");const detail=add(td,"details");add(detail,"summary",r.flags.map(f=>labels[f]||f).join(" · "));
 const list=add(detail,"ul");for(const action of r.actions)add(list,"li",action);
 }
 if(!rows.length){const tr=add(body,"tr");add(tr,"td","No opportunities match these filters.").colSpan=7}
}
el("reset").addEventListener("click",()=>{for(const id of ["priority","flag","market","owner"])el(id).value="";render()});
const d=data.duplicate_screen,dup=el("duplicates");
add(dup,"p",d.candidate_group_count+" candidate groups · "+d.candidate_opportunity_count+" opportunities");
add(dup,"strong","Reported pipeline: "+money(d.reported_pipeline_minor_units));
if(data.possible_duplicate_groups.length){add(dup,"p","Hypothetical reduction if every group is confirmed and one record per group retained: "+money(d.hypothetical_reduction_minor_units));
add(dup,"p","Hypothetical remaining pipeline: "+money(d.hypothetical_pipeline_if_all_groups_confirmed_and_one_retained));
for(const g of data.possible_duplicate_groups){const det=add(dup,"details");add(det,"summary",g.count+" records · "+money(g.reported_minor_units)+" · potential reduction "+money(g.hypothetical_reduction_minor_units));add(det,"p","Account "+g.account_id+" · Owner "+g.owner_id+" · Close date "+g.close_date);add(det,"p",g.opportunity_ids.join(", "));}
}else add(dup,"p","No exact-key candidates found. This does not rule out other duplicates.");
const own=el("owners");add(own,"p",data.open_owner_count+" distinct owner IDs in the open pipeline. Names, roles and quota attainment are unavailable.");
if(data.open_owner_count===1)add(own,"p","Single-owner capture: comparative representative performance cannot be assessed.");
for(const [id,g] of Object.entries(data.owner_review)){add(own,"p",id+" · "+g.all_flagged.count+" flagged · "+g.high.count+" high priority · "+money(g.high.amount_minor_units)+" high-priority pipeline")}
if(!Object.keys(data.owner_review).length)add(own,"p","No owner review records.");
for(const s of data.limitations)add(el("limitations"),"li",s);
render();
</script></body></html>"""
