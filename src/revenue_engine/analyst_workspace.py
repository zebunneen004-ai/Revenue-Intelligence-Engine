"""Local-only browser workspace for the deterministic grounded analyst."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
import webbrowser

from .grounded_query import Analyst, METRICS, QUESTIONS
from .local_router import MODELS
from .analytical_comparison import compare, config as comparison_config
from .comparison_router import comparison_question, propose_comparison
from .conversation_scope import is_followup, propose_followup
from .lead_workspace import CommercialWorkspace, LeadAnalyst, LEAD_METRICS, LEAD_FIELDS, LEAD_QUESTIONS

MAX_BODY = 8192


def dispatch(analyst, body, router=None):
    if not isinstance(body, dict):
        raise ValueError("Expected an object")
    if set(body) in ({"question"}, {"question","context"}) and isinstance(body["question"], str):
        question = body["question"].strip()
        if not question or len(question) > 1000:
            raise ValueError("Question must contain 1–1000 characters")
        if is_followup(question):
            return propose_followup(analyst, question, body.get("context", []))
        if comparison_question(question):
            return propose_comparison(analyst,question,router)
        if isinstance(analyst, CommercialWorkspace):
            return analyst.route_question(question, router)
        return analyst.ask(question) if router is None else router.propose(analyst, question)
    if set(body) == {"comparison"}:
        return {**compare(analyst,body["comparison"]),"interpreter":"Explicit structured comparison","routing_path":"structured_comparison"}
    if set(body) == {"query"}:
        return {**analyst.query(body["query"]), "interpreter":"Explicit structured query", "routing_path":"structured"}
    raise ValueError("Expected one question or structured query")


def render_page(analyst, token, ai_enabled=False, local_enabled=False):
    config = {"as_of": analyst.day.isoformat(), "currency": analyst.currency,
              "token": token, "ai_enabled": ai_enabled, "local_enabled": local_enabled, "questions": [q.capitalize()+"?" for q in QUESTIONS if "prioritize" not in q],
              "metrics": list(METRICS), "filters": analyst.allowed}
    if isinstance(analyst, CommercialWorkspace):
        config.update(metrics=analyst.metrics, lead_as_of=analyst.leads.day.isoformat(),
                      lead_metrics=list(LEAD_METRICS), lead_fields=list(LEAD_FIELDS))
        config["questions"] += [q.capitalize()+"?" for q in LEAD_QUESTIONS]
    config["comparison"] = comparison_config(analyst)
    raw = json.dumps(config, ensure_ascii=True).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return HTML.replace("__CONFIG__", raw, 1)


def make_server(analyst, port=8765, router=None):
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            # Do not log questions, data or credentials.
            pass

        def send(self, code, content, content_type):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(content)

        def json_response(self, code, value):
            self.send(code, json.dumps(value, ensure_ascii=True).encode("utf-8"), "application/json; charset=utf-8")

        def valid_host(self):
            return self.headers.get_all("Host") == [f"127.0.0.1:{self.server.server_port}"]

        def do_GET(self):
            if not self.valid_host():
                self.json_response(403, {"error":"Local host required"})
                return
            if self.path != "/":
                self.json_response(404, {"error":"Not found"})
                return
            self.send(200, render_page(analyst, token, router is not None and not getattr(router, 'local_only', False), getattr(router, 'local_only', False)).encode("utf-8"), "text/html; charset=utf-8")

        def do_POST(self):
            if not self.valid_host() or self.headers.get("Origin") != f"http://127.0.0.1:{self.server.server_port}" or not secrets.compare_digest(self.headers.get("X-Analyst-Token",""), token):
                self.json_response(403, {"error":"Local session verification failed"})
                return
            if self.path != "/ask":
                self.json_response(404, {"error":"Not found"})
                return
            if self.headers.get("Transfer-Encoding") or self.headers.get_content_type() != "application/json":
                self.json_response(415, {"error":"JSON request required"})
                return
            try:
                length = int(self.headers.get("Content-Length","0"))
                if not 0 < length <= MAX_BODY:
                    raise ValueError("Invalid request size")
                body = json.loads(self.rfile.read(length))
                result = dispatch(analyst, body, router)
            except (ValueError, TypeError, KeyError, ArithmeticError):
                self.json_response(400, {"error":"Unsupported or invalid query. Check selected filters."})
                return
            self.json_response(200, result)

        def setup(self):
            super().setup()
            self.connection.settimeout(10)

    return HTTPServer(("127.0.0.1", port), Handler)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot", type=Path)
    p.add_argument("--lead-snapshot",type=Path,help="Optional verified synthetic Lead snapshot")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--open", action="store_true", help="Open the local browser")
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--ai", action="store_true", help="Optional paid OpenAI routing for synthetic questions only")
    modes.add_argument("--local-ai", action="store_true", help="Use local Ollama; no paid provider fallback")
    p.add_argument("--local-model", default="qwen3:4b", choices=MODELS)
    args = p.parse_args()
    try:
        analyst = Analyst.from_snapshot(args.snapshot)
        if args.lead_snapshot:
            analyst = CommercialWorkspace(analyst, LeadAnalyst.from_snapshot(args.lead_snapshot))
            print("Verified Lead snapshot:", analyst.leads.day.isoformat(), "(GST)", flush=True)
        router = None
        if args.local_ai:
            from .local_router import LocalRouter
            router = LocalRouter(args.local_model)
            print("Local AI mode: Ollama on 127.0.0.1:11434. No paid fallback. Disable Ollama cloud features before use.")
        elif args.ai:
            from getpass import getpass
            from .llm_router import OpenAIRouter
            print("AI mode: question text is sent to OpenAI; use fictional questions only. API charges may apply.")
            router = OpenAIRouter(getpass("OpenAI API key (hidden): "))
        with make_server(analyst, args.port, router) as server:
            url = f"http://127.0.0.1:{server.server_port}/"
            print("Verified snapshot:", analyst.day.isoformat(), "(GST)", flush=True)
            print("Local analyst workspace:", url, flush=True)
            print("Keep this terminal open. Ctrl+C stops the workspace.", flush=True)
            if args.open:
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print("Workspace stopped.")
        return 0
    except (ValueError, OSError, KeyError, TypeError, ArithmeticError):
        print("Workspace could not start: verify snapshot integrity or local port availability.")
        return 1


HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Revenue Intelligence | Analyst workspace</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f1f5f9;color:#18283a;font:15px/1.55 system-ui,sans-serif}
header{background:#122d47;color:white;padding:28px max(24px,calc((100vw - 1120px)/2))}header h1{margin:5px 0;font-size:30px}header p{margin:0;color:#d4e2ef}
main{max-width:1160px;margin:auto;padding:24px}.notice,.panel{background:white;padding:18px;border:1px solid #dbe4ed;border-radius:10px;margin-bottom:16px}.notice{border-left:4px solid #16877f}.muted,small{color:#576b7d;font-size:13px}
h2{font-size:18px;margin:0 0 10px}.prompts{display:flex;flex-wrap:wrap;gap:8px}button,select,input{font:inherit;border:1px solid #c5d1df;border-radius:6px;padding:10px;color:#18283a;background:white}button{cursor:pointer}button.primary{background:#173c57;color:white}button:disabled{opacity:.55;cursor:wait}button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid #267e90;outline-offset:2px}
.composer{display:flex;gap:10px;margin-top:14px}.composer input{flex:1;min-width:0}.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}label{display:block;font-weight:650;font-size:13px}select{width:100%;margin-top:4px}
.turn{border-top:1px solid #dbe4ed;padding:16px 0}.question{background:#edf3f8;border-radius:7px;padding:10px;font-weight:650;overflow-wrap:anywhere}.answer{font-size:17px;font-weight:650;overflow-wrap:anywhere}.unavailable{color:#875810}details{margin:10px 0}summary{cursor:pointer;color:#125c69;font-weight:650}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;background:#f4f7fa;padding:12px;max-height:350px;overflow:auto}.tablewrap{overflow:auto;max-height:350px}table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:left;padding:9px;border-bottom:1px solid #e5edf2;vertical-align:top}th{position:sticky;top:0;background:#edf3f8}footer{font-size:12px;color:#576b7d}@media(max-width:700px){.grid{grid-template-columns:1fr 1fr}main{padding:12px}}
</style></head><body><header><small style="color:#b7d9d6">Revenue Intelligence Engine / V2</small><h1>Revenue Analyst</h1><p id="source"></p></header><main>
<div class="notice" id="modeNotice"><strong>Offline analytical prototype.</strong> Exact supported questions and structured filters only. No language model, external requests or live Salesforce refresh. Bounded follow-ups use completed scopes.</div>
<section class="panel"><h2>Ask about your snapshot</h2><p class="muted">Choose a predefined question for an immediate calculation, or type a question for an AI query suggestion. Review the suggested scope before running it.</p><div id="prompts" class="prompts"></div>
<p id="reviewHint" role="status" class="muted" hidden>Review the pending suggestion below before asking another question.</p><form id="askForm" class="composer"><input id="question" aria-label="Question about the snapshot" maxlength="1000" required placeholder="What is our open pipeline?"><button class="primary" type="submit">Ask</button></form></section>
<section class="panel"><details><summary>Build a precise analytical query</summary><form id="queryForm"><div id="filters" class="grid"></div><p class="muted">Optional filters combine with AND. Duplicate screening is full snapshot only.</p><button class="primary" type="submit">Run query</button></form></details></section>
<section class="panel"><details><summary>Compare groups</summary><form id="compareForm"><div id="compareFilters" class="grid"></div><p class="muted">Choose the same metric for two distinct groups. The first is the baseline. Uses all captured dates; no extra filters in this interface yet.</p><button class="primary" type="submit">Compare groups</button></form></details></section>
<section class="panel"><h2>Answers and supporting evidence</h2><p id="context" class="muted">No completed query context.</p><p id="status" role="status">Ready.</p><div id="turns" aria-live="polite"></div><button id="clear" type="button">Clear conversation</button></section>
<footer>Saved synthetic Salesforce data only. No CRM changes. Answers are calculated in Python from the verified snapshot, not generated by a language model.</footer></main>
<script type="application/json" id="config">__CONFIG__</script><script>
"use strict";
const cfg=JSON.parse(document.getElementById("config").textContent);
const el=id=>document.getElementById(id);
function add(parent,tag,value,cls){const n=document.createElement(tag);if(value!==undefined)n.textContent=value;if(cls)n.className=cls;parent.appendChild(n);return n}
el("source").textContent="Opportunity snapshot "+cfg.as_of+" (GST) · "+cfg.currency+" · Synthetic data"+(cfg.lead_as_of?" | Lead snapshot "+cfg.lead_as_of+" (GST) · separate cohort":"");
const isLead=m=>(cfg.lead_metrics||[]).includes(m);
if(cfg.local_enabled)el("modeNotice").textContent="Local AI interpretation enabled. Questions go to Ollama on this computer. AI suggestions require your review before calculation. No paid API fallback. Bounded follow-ups reuse completed query scopes in this browser tab.";
else if(cfg.ai_enabled)el("modeNotice").textContent="AI-assisted interpretation enabled. Non-predefined question text is sent to OpenAI. Use synthetic questions only; no confidential content. Calculations and records stay local. AI suggestions require your review before calculation. Bounded follow-ups reuse completed query scopes in this browser tab. API charges may apply.";
const label=v=>v.replaceAll("_"," ");
for(const q of cfg.questions){const b=add(el("prompts"),"button",q);b.type="button";b.addEventListener("click",()=>{el("question").value=q;ask({question:q},q)})}
const selects={};
function select(key,values,optional){const box=add(el("filters"),"div");const l=add(box,"label",label(key));l.htmlFor="f_"+key;const s=add(box,"select");s.id="f_"+key;selects[key]=s;if(optional)add(s,"option","Any").value="";for(const v of values)add(s,"option",label(v)).value=v}
select("metric",cfg.metrics,false);for(const [key,values] of Object.entries(cfg.filters))select(key,values,true);
function sync(){const m=selects.metric.value;for(const [key,s] of Object.entries(selects)){if(key==="metric")continue;s.disabled=isLead(m)?!(cfg.lead_fields||[]).includes(key):(cfg.lead_fields||[]).includes(key)||m==="duplicate_screen"||(["priority","flag"].includes(key)&&m!=="review_queue");s.parentElement.hidden=s.disabled;if(s.disabled)s.value=""}}
selects.metric.addEventListener("change",sync);sync();
const cmp={};
function cmpSelect(key,labelText){const box=add(el("compareFilters"),"div");const l=add(box,"label",labelText);l.htmlFor="cmp_"+key;const s=add(box,"select");s.id=l.htmlFor;cmp[key]=s;return s}
function options(s,values){s.replaceChildren();for(const v of values)add(s,"option",label(v)).value=v}
cmpSelect("metric","Metric");cmpSelect("dimension","Compare by");cmpSelect("first","First group (baseline)");cmpSelect("second","Second group");
function cmpGroups(){const vals=cfg.comparison[cmp.metric.value]?.[cmp.dimension.value]||[];options(cmp.first,vals);options(cmp.second,vals);if(vals.length>1)cmp.second.selectedIndex=1}
function cmpDimensions(){options(cmp.dimension,Object.keys(cfg.comparison[cmp.metric.value]||{}));cmpGroups()}
options(cmp.metric,Object.keys(cfg.comparison||{}).filter(k=>Object.keys(cfg.comparison[k]).length));cmpDimensions();
cmp.metric.addEventListener("change",cmpDimensions);cmp.dimension.addEventListener("change",cmpGroups);
let busy=false;
let pendingReview=null;
let history=[];
function updateContext(r){
 if(r&&r.status==="confirmation_required")return;
 const q=r?.query;
 if(r?.status==="ok"&&q&&["open_pipeline","weighted_pipeline","lead_count","lead_conversion","lead_to_opportunity"].includes(q.metric)&&!q.lead_group_by){history=[...history,q].slice(-2)}
 else history=[];
 el("context").textContent=history.length?"Follow-up context (last completed queries): "+history.map(x=>Object.entries(x).map(([k,v])=>label(k)+" = "+label(v)).join(" · ")).join(" | "):"No completed query context.";
}
function setBusy(value){
 busy=value;
 for(const b of document.querySelectorAll("button"))b.disabled=busy||!!(pendingReview&&!pendingReview.contains(b)&&b.id!=="clear");
 el("question").disabled=busy||!!pendingReview;
 el("reviewHint").hidden=!pendingReview;
}
function finishReview(){pendingReview=null;setBusy(busy)}
const metricLabels={lead_count:"All leads in creation cohort",lead_conversion:"Converted leads / all leads",lead_to_opportunity:"Opportunity-linked leads / all leads",open_pipeline:"Unweighted open deal value",weighted_pipeline:"CRM-probability-weighted open deal value (not predicted revenue)",review_queue:"Unique flagged open opportunities",duplicate_screen:"Full-snapshot duplicate candidate screening"};
const periodLabels={all:"All close dates",current_month_remaining:"Remaining calendar month (including snapshot date; excludes overdue)",next_calendar_month:"Next calendar month",next_90_days:"Snapshot date through day 89",past_due:"Before snapshot date"};
const scopeLabels={market:"Billing country (not sales territory)",forecast_category:"Forecast category",opportunity_type:"Opportunity type",owner_id:"Owner ID",period:"Close-date period",priority:"Review priority",flag:"Review flag"};
function showProposal(turn,question,r){
 const box=add(turn,"div",undefined,"notice");
 add(box,"h2","Review before calculation");
 add(box,"p","Check that the metric, groups and filters match your question. No figures have been calculated yet.");
 const tbl=add(box,"table");
 const c=r.query.comparison;
 const metric=c?c.metric:r.query.metric;
 const fields=[["Metric",metricLabels[metric]||label(metric)]];
 const leadLabels={lead_country:"Lead country (not sales territory)",lead_source:"Lead source",lead_owner_id:"Lead owner ID",lead_period:"Creation-date cohort (GST)",lead_group_by:"Breakdown"};
 const leadPeriods={all:"All creation dates through capture",this_month:"This calendar month through capture",last_month:"Previous calendar month"};
 if(c){fields.push(["Compare by",leadLabels[c.dimension]||scopeLabels[c.dimension]||label(c.dimension)],["Groups in order",c.values.join(" → ")],["Baseline",c.values[0]],["Date scope",isLead(metric)?(leadPeriods[c.filters.lead_period||"all"]||c.filters.lead_period):(periodLabels[c.filters.period||"all"]||c.filters.period)],["Common filters",Object.entries(c.filters).filter(([k])=>!["period","lead_period"].includes(k)).map(([k,v])=>(leadLabels[k]||scopeLabels[k]||label(k))+" = "+v).join(" · ")||"None — all other available records"])}
 else for(const [key,name] of Object.entries(isLead(r.query.metric)?leadLabels:scopeLabels)){
   if(r.query.metric==="duplicate_screen"||(["priority","flag"].includes(key)&&r.query.metric!=="review_queue"))continue;
   const value=key==="lead_period"?leadPeriods[r.query[key]||"all"]:key==="period"?(periodLabels[r.query[key]||"all"]||r.query[key]):(r.query[key]||"Any — no filter");
   fields.push([name,value]);
 }
 for(const [name,value] of fields){const tr=add(tbl,"tr");add(tr,"th",name);add(tr,"td",value)}
 if(r.query.metric==="duplicate_screen")add(box,"p","All markets and all open opportunities; no filters.");
 add(box,"p","Snapshot: "+r.as_of+" (GST) · "+(r.currency||"Lead counts and percentages")+" · Synthetic data");
 const actions=add(box,"div",undefined,"prompts");pendingReview=actions;
 const approve=add(actions,"button","Confirm and calculate","primary");approve.type="button";
 const reject=add(actions,"button","Reject suggestion");reject.type="button";
 approve.addEventListener("click",()=>{if(busy||pendingReview!==actions)return;actions.remove();finishReview();add(box,"p","Scope submitted by user.");ask(c?{comparison:c}:{query:r.query},"Confirmed scope for: "+question)});
 reject.addEventListener("click",()=>{if(busy||pendingReview!==actions)return;actions.remove();finishReview();updateContext(null);el("status").textContent="Ready.";add(box,"p","Rejected. No calculation run. Use the structured query builder or rephrase your question.");});
}
function show(question,r){const turn=add(el("turns"),"article",undefined,"turn");add(turn,"p",question,"question");add(turn,"p",r.answer,"answer "+(r.status==="unavailable"?"unavailable":""));
 add(turn,"small","Source: "+r.as_of+" (GST) · "+r.source+" · "+r.status.toUpperCase());
 if(r.interpreter)add(turn,"p","Interpretation: "+r.interpreter,"muted");
 if(r.status==="confirmation_required"){showProposal(turn,question,r);return;}
 if(r.query){const q=add(turn,"details");add(q,"summary","Query scope");add(q,"pre",JSON.stringify(r.query,null,2))}
 if(r.metrics){const m=add(turn,"details");add(m,"summary",r.currency?"Calculated metrics (minor units: 100 = 1 currency unit)":"Calculated lead metrics");add(m,"pre",JSON.stringify(r.metrics,null,2))}
 if(r.comparison){const table=add(turn,"table");const head=add(table,"tr");for(const col of ["Group","Value","Difference from baseline"])add(head,"th",col);for(const g of r.comparison.groups){const tr=add(table,"tr");for(const val of [g.group,g.value,g.difference_from_first])add(tr,"td",val)}const d=add(turn,"details");add(d,"summary","Full metrics by group");add(d,"pre",JSON.stringify(r.comparison.groups,null,2))}
 if(r.cohort_scope){const scope=add(turn,"details");add(scope,"summary","Actual creation cohort");add(scope,"pre",JSON.stringify(r.cohort_scope,null,2))}
 if(r.breakdown){const table=add(turn,"table");const head=add(table,"tr");for(const col of ["Group","Leads","Converted","Conversion %","Lead-to-opportunity %"])add(head,"th",col);for(const [name,g] of Object.entries(r.breakdown)){const tr=add(table,"tr");for(const val of [name,g.leads,g.converted_leads,g.lead_conversion_pct??"Unavailable",g.lead_to_opportunity_pct??"Unavailable"])add(tr,"td",String(val))}}
 const det=add(turn,"details");add(det,"summary","View supporting evidence · "+r.evidence.length+" entries");
 if(!r.evidence.length)add(det,"p","No evidence entries returned.");
 else{const table=add(add(det,"div",undefined,"tablewrap"),"table");const keys=[...new Set(r.evidence.flatMap(row=>Object.keys(row)))];const head=add(add(table,"thead"),"tr");for(const k of keys)add(head,"th",label(k));const body=add(table,"tbody");for(const row of r.evidence){const tr=add(body,"tr");for(const k of keys){const v=row[k];add(tr,"td",v===undefined||v===null?"—":Array.isArray(v)?v.join("; "):String(v))}}}
 if(r.status==="ok"&&r.comparison){
   add(turn,"p","Synthetic data only. Differences describe the selected records, not causes or real market performance.","muted");
   const notes=add(turn,"details");add(notes,"summary","Methodology and limitations · "+r.limitations.length+" notes");
   const limits=add(notes,"ul");for(const s of r.limitations)add(limits,"li",s,"muted");
 }else{const limits=add(turn,"ul");for(const s of r.limitations)add(limits,"li",s,"muted");}
}
async function ask(body,question){if(busy)return;if(pendingReview){el("status").textContent="Confirm or reject the pending suggestion first.";pendingReview.scrollIntoView({block:"nearest"});return;}if(body.question!==undefined)body={...body,context:history};setBusy(true);el("status").textContent="Checking verified data…";try{const response=await fetch("/ask",{method:"POST",headers:{"Content-Type":"application/json","X-Analyst-Token":cfg.token},body:JSON.stringify(body)});const data=await response.json();if(!response.ok)throw Error(data.error||"Query failed");show(question,data);updateContext(data);el("status").textContent=pendingReview?"Confirm or reject the suggestion before continuing.":"Ready.";if(pendingReview)pendingReview.scrollIntoView({block:"nearest"});}catch(e){updateContext(null);el("status").textContent="Query could not be completed: "+e.message}finally{setBusy(false);if(pendingReview)pendingReview.querySelector("button").focus({preventScroll:true});else el("question").focus({preventScroll:true})}}
el("askForm").addEventListener("submit",e=>{e.preventDefault();const q=el("question").value.trim();if(q)ask({question:q},q)});
el("queryForm").addEventListener("submit",e=>{e.preventDefault();const q={};for(const [key,s] of Object.entries(selects))if(!s.disabled&&s.value)q[key]=s.value;ask({query:q},"Structured query: "+Object.entries(q).map(([k,v])=>label(k)+" = "+label(v)).join(" · "))});
el("compareForm").addEventListener("submit",e=>{e.preventDefault();if(!cmp.metric.value||!cmp.dimension.value||!cmp.first.value||cmp.first.value===cmp.second.value){el("status").textContent="Choose two distinct available groups.";return}const request={metric:cmp.metric.value,dimension:cmp.dimension.value,values:[cmp.first.value,cmp.second.value],filters:{}};ask({comparison:request},"Compare "+label(request.metric)+": "+request.values.join(" versus "))});
el("clear").addEventListener("click",()=>{if(busy)return;el("turns").replaceChildren();finishReview();updateContext(null);el("status").textContent="Ready.";el("question").focus({preventScroll:true})});
</script></body></html>"""

if __name__ == "__main__":
    raise SystemExit(main())
