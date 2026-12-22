"""Local-only browser workspace for the deterministic grounded analyst."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
import webbrowser

from ..grounded_query import Analyst, METRICS, QUESTIONS
from .derived_metrics import config as derived_config, execute as execute_derived
from .dependent_analysis import config as dependent_config, execute as execute_dependent
from .dependent_query_router import is_dependent_question, propose as propose_dependent
from .derived_query_router import is_derived_question, propose as propose_derived
from ..commercial_brief import money, load_commercial
from ..historical_analyst import QUESTION as HISTORY_QUESTION, is_history_question, history_answer
from ..leadership_brief import compare as compare_history
from ..historical_risk import compare_high_priority
from .multi_query import propose as propose_plan, execute as execute_plan, is_multi_question
from .lead_router import route_question
from .local_router import MODELS
from .analytical_comparison import compare, config as comparison_config
from .comparison_router import comparison_question, propose_comparison
from .country_ranking import ranking_question, propose as propose_ranking, execute as execute_ranking
from .composite_plan import propose as propose_composite, execute as execute_composite, is_composite_question
from .tool_planner import propose as propose_tool_plan
from .advanced_query_router import is_advanced_question, propose as propose_advanced
from .conversation_scope import is_followup, propose_followup
from ..lead_workspace import CommercialWorkspace, LeadAnalyst, LEAD_METRICS, LEAD_FIELDS, LEAD_QUESTIONS

MAX_BODY = 8192


def dispatch(analyst, body, router=None, history=None):
    if not isinstance(body, dict):
        raise ValueError("Expected an object")
    if set(body) in ({"question"}, {"question","context"}) and isinstance(body["question"], str):
        question = body["question"].strip()
        if not question or len(question) > 1000:
            raise ValueError("Question must contain 1–1000 characters")
        if is_dependent_question(question):
            return propose_dependent(analyst,question,router)
        if is_derived_question(question):
            return propose_derived(analyst,question,router)
        if is_advanced_question(question):
            return propose_advanced(analyst,question,router)
        if is_composite_question(question):
            return propose_composite(analyst,question,router)
        if is_history_question(question):
            opp = analyst.opportunities if isinstance(analyst, CommercialWorkspace) else analyst
            return history_answer(opp, history)
        if is_followup(question):
            return propose_followup(analyst, question, body.get("context", []))
        if ranking_question(question):
            return propose_ranking(analyst,question)
        if is_multi_question(question):
            # Never silently fall through to a single-operation result.
            return propose_plan(analyst,question,router)
        if comparison_question(question):
            return propose_comparison(analyst,question,router)
        if isinstance(analyst, CommercialWorkspace):
            return route_question(analyst, question, router)
        return analyst.ask(question) if router is None else router.propose(analyst, question)
    if set(body) == {"dependent"}:
        return execute_dependent(analyst,body["dependent"])
    if set(body) == {"derived"}:
        return execute_derived(analyst,body["derived"])
    if set(body) == {"composite"}:
        return execute_composite(analyst,body["composite"])
    if set(body) == {"tool_question"}:
        return propose_tool_plan(analyst,body["tool_question"],router)
    if set(body) == {"plan_question"}:
        if is_dependent_question(body["plan_question"]):
            return propose_dependent(analyst,body["plan_question"],router)
        if is_derived_question(body["plan_question"]):
            return propose_derived(analyst,body["plan_question"],router)
        if is_advanced_question(body["plan_question"]):
            return propose_advanced(analyst,body["plan_question"],router)
        return propose_plan(analyst,body["plan_question"],router)
    if set(body) == {"plan"}:
        return execute_plan(analyst,body["plan"])
    if set(body) == {"ranking"}:
        return execute_ranking(analyst,body["ranking"])
    if set(body) == {"comparison"}:
        return {**compare(analyst,body["comparison"]),"interpreter":"Explicit structured comparison","routing_path":"structured_comparison"}
    if set(body) == {"query"}:
        return {**analyst.query(body["query"]), "interpreter":"Explicit structured query", "routing_path":"structured"}
    raise ValueError("Expected one question or structured query")


def snapshot_overview(analyst):
    """Full-snapshot display only; never used as conversational context."""
    sections=[]
    opp=analyst.opportunities if isinstance(analyst,CommercialWorkspace) else analyst
    if isinstance(opp,Analyst):
        opened=opp.query({"metric":"open_pipeline"})["metrics"]
        weighted=opp.query({"metric":"weighted_pipeline"})["metrics"]
        queued=opp.query({"metric":"review_queue","priority":"high"})["metrics"]
        total=opened["amount_minor_units"]
        weighted_value=weighted["weighted_minor_units"]
        cards=[
            {"label":"Open pipeline","value":money(total,opp.currency),"note":f"{opened['count']} open opportunities"},
            {"label":"Weighted pipeline","value":money(weighted_value,opp.currency) if weighted_value is not None else "Unavailable",
             "note":f"CRM probability coverage: {weighted['probability_covered_count']}/{opened['count']} · not a forecast"},
            {"label":"High-priority review","value":money(queued["amount_minor_units"],opp.currency),
             "note":f"{queued['count']} flagged opportunities · affected open value, not loss"},
        ]
        sections.append({"title":"Opportunity snapshot","date":opp.day.isoformat(),"cards":cards})
    if isinstance(analyst,CommercialWorkspace):
        m=analyst.leads.query({"metric":"lead_conversion"})["metrics"]
        def rate(key):
            return m[key]+"%" if m[key] is not None else "Unavailable"
        sections.append({"title":"Lead snapshot","date":analyst.leads.day.isoformat(),"cards":[
            {"label":"Total leads","value":str(m["leads"]),"note":"All captured creation dates"},
            {"label":"Lead conversion","value":rate("lead_conversion_pct"),"note":f"{m['converted_leads']} of {m['leads']} leads"},
            {"label":"Lead-to-opportunity","value":rate("lead_to_opportunity_pct"),"note":f"{m['leads_linked_to_opportunity']} of {m['leads']} leads · not won deals"},
        ]})
    return sections


def render_page(analyst, token, ai_enabled=False, local_enabled=False, history=None):
    config = {"as_of": analyst.day.isoformat(), "currency": analyst.currency,
              "token": token, "ai_enabled": ai_enabled, "local_enabled": local_enabled, "questions": [q.capitalize()+"?" for q in QUESTIONS if "prioritize" not in q],
              "metrics": list(METRICS), "filters": analyst.allowed}
    if isinstance(analyst, CommercialWorkspace):
        config.update(metrics=analyst.metrics, lead_as_of=analyst.leads.day.isoformat(),
                      lead_metrics=list(LEAD_METRICS), lead_fields=list(LEAD_FIELDS))
        config["questions"] += [q.capitalize()+"?" for q in LEAD_QUESTIONS]
    config["derived"] = derived_config(analyst)
    config["dependent"] = dependent_config(analyst)
    config["comparison"] = comparison_config(analyst)
    config["overview"] = snapshot_overview(analyst)
    if history is not None:
        config["questions"].append(HISTORY_QUESTION)
        config["history_period"] = [history["movement"]["previous_date"], history["movement"]["current_date"]]
    raw = json.dumps(config, ensure_ascii=True).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return HTML.replace("__CONFIG__", raw, 1)


def make_server(analyst, port=8765, router=None, history=None):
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
            self.send(200, render_page(analyst, token, router is not None and not getattr(router, 'local_only', False), getattr(router, 'local_only', False), history=history).encode("utf-8"), "text/html; charset=utf-8")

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
                result = dispatch(analyst, body, router, history=history)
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
    p.add_argument("--previous-snapshot",type=Path,help="Earlier comparable commercial opportunity snapshot")
    p.add_argument("--confirm-comparable-captures",action="store_true",help="Confirm same developer org, scope and record visibility")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--open", action="store_true", help="Open the local browser")
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--ai", action="store_true", help="Optional paid OpenAI routing for synthetic questions only")
    modes.add_argument("--local-ai", action="store_true", help="Use local Ollama; no paid provider fallback")
    p.add_argument("--local-model", default="qwen3:4b", choices=MODELS)
    args = p.parse_args()
    if bool(args.previous_snapshot) != args.confirm_comparable_captures:
        p.error("Use --previous-snapshot and --confirm-comparable-captures together")
    try:
        analyst = Analyst.from_snapshot(args.snapshot)
        history = None
        if args.previous_snapshot:
            previous_commercial = load_commercial(args.previous_snapshot)
            history = compare_history(previous_commercial, load_commercial(args.snapshot),
                                      source="synthetic_salesforce_captures")
            if "advanced_fields_sha256" in previous_commercial[0]:
                history["review_change"] = compare_high_priority(Analyst.from_snapshot(args.previous_snapshot), analyst)
            print("Historical comparison:", history["movement"]["previous_date"], "to", history["movement"]["current_date"], "(GST)", flush=True)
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
        with make_server(analyst, args.port, router, history=history) as server:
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

:root{--ink:#20262d;--muted:#5e6875;--accent:#a91c32;--line:#dfe4e9;--surface:#fff;--canvas:#f5f6f8}
body{background:var(--canvas);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
header{background:#20262d;padding:22px max(24px,calc((100vw - 1320px)/2));border-bottom:4px solid var(--accent)}
header h1{font-size:30px;letter-spacing:-.7px;margin:6px 0}header p{font-size:13px;color:#e2e6eb}
main{max-width:1368px;padding:24px}
.panel,.notice{border:1px solid var(--line);border-radius:10px;padding:20px;box-shadow:0 2px 5px #20262d06}
.notice{border-left:4px solid var(--accent)}.muted,small{color:var(--muted)}
h2{letter-spacing:-.2px}button.primary{background:var(--accent);border-color:var(--accent);color:white}button.primary:hover:not(:disabled){background:#8a1628}
button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid #a91c32;outline-offset:3px}
button{padding:9px 12px}button:hover:not(:disabled){border-color:var(--accent)}
.overview{margin-bottom:22px}.overview-heading{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}.overview-heading h2{font-size:21px;margin:0}
.snapshot-row{margin-top:14px}.snapshot-title{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:8px}.snapshot-title h3{font-size:14px;letter-spacing:.2px;margin:0}
.kpi-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.kpi{background:white;border:1px solid var(--line);border-radius:9px;padding:16px;min-width:0}
.kpi-label{font-size:12px;font-weight:650;color:var(--muted)}.kpi-value{font-size:clamp(19px,2.2vw,30px);font-weight:700;letter-spacing:-.65px;font-variant-numeric:tabular-nums;overflow-wrap:anywhere;margin:5px 0}
.kpi-note{font-size:12px;color:var(--muted);margin:0}
.workspace{display:grid;grid-template-columns:minmax(280px,360px) minmax(0,1fr);gap:18px;align-items:start}.workspace>div{min-width:0}
.workspace .grid{grid-template-columns:1fr 1fr}.workspace .prompts{gap:6px}.workspace .prompts button{font-size:12px;text-align:left}
#askForm{flex-wrap:wrap}#askForm input{flex:1 1 160px}.turn{border-top:1px solid var(--line);padding:20px 0}.question{background:#f0f1f4;border-left:3px solid #697586}.answer{font-size:17px;line-height:1.6}
.result-head{display:flex;justify-content:space-between;align-items:center;gap:10px}.result-head h2{margin:0}.result-head button{font-size:12px}
.compare-visual{margin:16px 0;padding:16px;border:1px solid var(--line);border-radius:8px;background:#fafbfc}
.compare-visual h3{font-size:14px;margin:0 0 12px}.chart-row{margin:10px 0}.chart-label{display:flex;justify-content:space-between;gap:12px;font-size:13px;overflow-wrap:anywhere}
.chart-label strong{font-variant-numeric:tabular-nums;text-align:right}.chart-track{height:12px;background:#e8ebef;border-radius:3px;overflow:hidden;margin-top:5px}.chart-fill{height:100%;background:#586677;border-radius:3px}.chart-fill.baseline{background:var(--accent)}
.chart-caption{margin:8px 0 0;font-size:12px;color:var(--muted)}.tablewrap{max-width:100%;overflow:auto}summary{color:#4a5461}footer{margin:16px 0}
@media(max-width:900px){.workspace{grid-template-columns:1fr}.kpi-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:540px){main{padding:12px}.kpi-grid{grid-template-columns:1fr}.panel,.notice{padding:14px}.workspace .grid{grid-template-columns:1fr}.result-head{flex-wrap:wrap}}

</style></head><body><header><small style="color:#e2e6eb">REVENUE INTELLIGENCE ENGINE / V2 · INDEPENDENT PORTFOLIO</small><h1>Commercial Intelligence Workspace</h1><p id="source"></p></header><main>
<div class="notice" id="modeNotice"><strong>Offline analytical prototype.</strong> Exact supported questions and structured filters only. No language model, external requests or live Salesforce refresh. Bounded follow-ups use completed scopes.</div>
<section id="overview" class="overview" aria-label="Full snapshot overview"><div class="overview-heading"><h2>Commercial overview</h2><span class="muted">Full snapshots · synthetic data · unaffected by query filters</span></div><div id="kpis"></div></section><div class="workspace"><div><section class="panel"><h2>Ask about your snapshot</h2><p class="muted">Ask a commercial question, or combine independent requests using complete clauses. Review the proposed scope before calculation.</p><div id="prompts" class="prompts"></div>
<p id="reviewHint" role="status" class="muted" hidden>Review the pending suggestion below before asking another question.</p><form id="askForm" class="composer"><input id="question" aria-label="Question about the snapshot" maxlength="1000" required placeholder="What is our open pipeline?"><button class="primary" type="submit">Ask</button><button id="planQuestion" type="button">Plan multiple metrics</button><button id="toolQuestion" type="button">AI tool planner (experimental)</button></form></section>
<section class="panel"><details><summary>Build a precise analytical query</summary><form id="queryForm"><div id="filters" class="grid"></div><p class="muted">Optional filters combine with AND. For probability filtering, choose both an operator and a threshold from 0 to 100. Duplicate screening is full snapshot only.</p><button class="primary" type="submit">Run query</button></form></details></section>
<section class="panel" id="derivedPanel"><details><summary>Derived commercial metrics</summary><form id="derivedForm"><div class="grid"><div><label for="derivedMetric">Metric</label><select id="derivedMetric"></select></div><div><label for="derivedCountry">Country</label><select id="derivedCountry"></select></div></div><p class="muted">All captured dates. Per-lead ratios use independent snapshots, not attributed revenue.</p><button class="primary" type="submit">Calculate derived metric</button></form></details></section>
<section class="panel" id="dependentPanel"><details><summary>Dependent country analysis</summary><form id="dependentForm"><div class="grid"><div><label for="selectionMetric">Select country by</label><select id="selectionMetric"></select></div><div><label for="selectionDirection">Selection direction</label><select id="selectionDirection"><option value="descending">Highest</option><option value="ascending">Lowest</option></select></div><div><label for="targetMetric">Then calculate for that country</label><select id="targetMetric"></select></div></div><p class="muted">All captured dates. No target calculation if there is a tie or a missing selection value.</p><button class="primary" type="submit">Run dependent analysis</button></form></details></section>
<section class="panel"><details><summary>Compare groups</summary><form id="compareForm"><div id="compareFilters" class="grid"></div><p class="muted">Choose the same metric for two distinct groups. The first is the baseline. Uses all captured dates; no extra filters in this interface yet.</p><button class="primary" type="submit">Compare groups</button></form></details></section>
</div><div><section class="panel"><div class="result-head"><h2>Analyst results</h2><button id="clear" type="button">Clear conversation</button></div><p id="context" class="muted">No completed query context.</p><p id="status" role="status">Ready.</p><div id="turns" aria-live="polite"></div></section></div></div>
<footer>Saved synthetic Salesforce data only. No CRM changes. Answers are calculated in Python from the verified snapshot, not generated by a language model.</footer></main>
<script type="application/json" id="config">__CONFIG__</script><script>
"use strict";
const cfg=JSON.parse(document.getElementById("config").textContent);
const el=id=>document.getElementById(id);
function add(parent,tag,value,cls){const n=document.createElement(tag);if(value!==undefined)n.textContent=value;if(cls)n.className=cls;parent.appendChild(n);return n}
el("source").textContent="Opportunity snapshot "+cfg.as_of+" (GST) · "+cfg.currency+" · Synthetic data"+(cfg.lead_as_of?" | Lead snapshot "+cfg.lead_as_of+" (GST) · separate cohort":"");
for(const section of cfg.overview||[]){
 const row=add(el("kpis"),"div",undefined,"snapshot-row");const heading=add(row,"div",undefined,"snapshot-title");
 add(heading,"h3",section.title);add(heading,"span",section.date+" (GST)","muted");
 const grid=add(row,"div",undefined,"kpi-grid");
 for(const k of section.cards){const card=add(grid,"div",undefined,"kpi");add(card,"div",k.label,"kpi-label");add(card,"div",k.value,"kpi-value");add(card,"p",k.note,"kpi-note")}
}
if(!cfg.overview?.length)el("overview").hidden=true;
if(cfg.history_period)el("source").textContent+=" | Historical comparison "+cfg.history_period.join(" → ")+" (GST)";
const isLead=m=>(cfg.lead_metrics||[]).includes(m);
if(cfg.local_enabled)el("modeNotice").textContent="Local AI interpretation enabled. Questions go to Ollama on this computer. AI suggestions require your review before calculation. No paid API fallback. Bounded follow-ups reuse completed query scopes in this browser tab.";
else if(cfg.ai_enabled)el("modeNotice").textContent="AI-assisted interpretation enabled. Non-predefined question text is sent to OpenAI. Use synthetic questions only; no confidential content. Calculations and records stay local. AI suggestions require your review before calculation. Bounded follow-ups reuse completed query scopes in this browser tab. API charges may apply.";
const label=v=>v.replaceAll("_"," ");
for(const q of cfg.questions){const b=add(el("prompts"),"button",q);b.type="button";b.addEventListener("click",()=>{el("question").value=q;ask({question:q},q)})}
const selects={};
function select(key,values,optional){const box=add(el("filters"),"div");const l=add(box,"label",label(key));l.htmlFor="f_"+key;const s=add(box,"select");s.id="f_"+key;selects[key]=s;if(optional)add(s,"option","Any").value="";for(const v of values)add(s,"option",label(v)).value=v}
select("metric",cfg.metrics,false);for(const [key,values] of Object.entries(cfg.filters))select(key,values,true);
select("next_step",["present","missing"],true);
select("probability_operator",["gt","gte","lt","lte","eq"],true);
const opLabels={gt:"Greater than (>)",gte:"At least (≥)",lt:"Less than (<)",lte:"At most (≤)",eq:"Equal to"};
for(const option of selects.probability_operator.options)if(option.value)option.textContent=opLabels[option.value];
const thresholdBox=add(el("filters"),"div");const thresholdLabel=add(thresholdBox,"label","Probability threshold (%)");thresholdLabel.htmlFor="f_probability_threshold";
const thresholdInput=add(thresholdBox,"input");thresholdInput.id=thresholdLabel.htmlFor;thresholdInput.type="number";thresholdInput.min="0";thresholdInput.max="100";thresholdInput.step="any";selects.probability_threshold=thresholdInput;
function sync(){const m=selects.metric.value;for(const [key,s] of Object.entries(selects)){if(key==="metric")continue;s.disabled=["next_step","probability_operator","probability_threshold"].includes(key)?!["open_pipeline","weighted_pipeline"].includes(m):isLead(m)?!(cfg.lead_fields||[]).includes(key):(cfg.lead_fields||[]).includes(key)||m==="duplicate_screen"||(["priority","flag"].includes(key)&&m!=="review_queue");s.parentElement.hidden=s.disabled;if(s.disabled)s.value=""}}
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
const scopeLabels={market:"Billing country (not sales territory)",forecast_category:"Forecast category",opportunity_type:"Opportunity type",owner_id:"Owner ID",period:"Close-date period",priority:"Review priority",flag:"Review flag",next_step:"Recorded next-step presence",probability_operator:"Probability operator",probability_threshold:"Probability threshold (%)"};
function showProposal(turn,question,r){
 const box=add(turn,"div",undefined,"notice");
 add(box,"h2","Review before calculation");
 add(box,"p","Check that the metric, groups and filters match your question. No figures have been calculated yet.");
 if(r.query.dependent){
   const q=r.query.dependent, scope=r.dependent_scope;
   const tbl=add(box,"table");
   for(const [k,v] of [["Step 1 · Selection metric",cfg.dependent[q.select_metric]],["Selection direction",q.direction==="ascending"?"Lowest":"Highest"],["Observed countries",scope.countries.join(", ")],["Step 2 · Target metric",cfg.dependent[q.target_metric]],["Target country","Unique first-ranked country from step 1"],["Dates","All captured dates"],["Sources",r.snapshot_label]]){const tr=add(tbl,"tr");add(tr,"th",k);add(tr,"td",v)}
   add(box,"p","Country definitions: "+scope.selection_dimension+" → "+scope.target_dimension+". No target calculation if selection has a tie or unavailable value.","muted");
   const actions=add(box,"div",undefined,"prompts");pendingReview=actions;
   const approve=add(actions,"button","Confirm both steps","primary");approve.type="button";
   const reject=add(actions,"button","Reject suggestion");reject.type="button";
   approve.addEventListener("click",()=>{if(busy||pendingReview!==actions)return;actions.remove();finishReview();add(box,"p","Scope submitted by user.");ask({dependent:q},"Confirmed dependent scope for: "+question)});
   reject.addEventListener("click",()=>{if(busy||pendingReview!==actions)return;actions.remove();finishReview();updateContext(null);add(box,"p","Rejected. No calculation run.");el("status").textContent="Ready."});
   return;
 }
 if(r.query.derived){
   const q=r.query.derived;
   const formulas={average_open_deal:"Open pipeline ÷ open opportunity count",open_pipeline_per_lead:"Open pipeline ÷ all captured leads",weighted_pipeline_per_lead:"CRM-weighted open pipeline ÷ all captured leads"};
   const tbl=add(box,"table");
   for(const [k,v] of [["Metric",cfg.derived[q.metric].label],["Formula",formulas[q.metric]],["Country",q.country||"All captured countries"],["Dates","All captured dates"],["Sources",r.snapshot_label]]){const tr=add(tbl,"tr");add(tr,"th",k);add(tr,"td",v)}
   add(box,"p","Per-lead ratios are descriptive, not attributed revenue or a record-level join.","muted");
   const actions=add(box,"div",undefined,"prompts");pendingReview=actions;
   const approve=add(actions,"button","Confirm and calculate","primary");approve.type="button";
   const reject=add(actions,"button","Reject suggestion");reject.type="button";
   approve.addEventListener("click",()=>{if(busy||pendingReview!==actions)return;actions.remove();finishReview();add(box,"p","Scope submitted by user.");ask({derived:q},"Confirmed derived scope for: "+question)});
   reject.addEventListener("click",()=>{if(busy||pendingReview!==actions)return;actions.remove();finishReview();updateContext(null);add(box,"p","Rejected. No calculation run.");el("status").textContent="Ready."});
   return;
 }
 if(r.query.composite){
   for(const [i,step] of r.query.composite.entries()){
     const q=step.request;add(box,"h3","Operation "+(i+1)+" · "+label(step.kind)+" · "+(metricLabels[q.metric]||label(q.metric)));
     add(box,"p","Snapshot: "+(isLead(q.metric)?cfg.lead_as_of:cfg.as_of)+" (GST)");
     const tbl=add(box,"table");
     const fieldNames={...scopeLabels,lead_country:"Lead country",lead_period:"Lead creation cohort",lead_source:"Lead source",lead_group_by:"Breakdown",lead_owner_id:"Lead owner ID"};
     const display=(k,v)=>k==="period"?(periodLabels[v]||({this_month:"Leads created this month",last_month:"Leads created last month"}[v])||v):k==="lead_period"?({all:"All captured creation dates",this_month:"Leads created this month",last_month:"Leads created last month"}[v]||v):v;
     const fields=step.kind==="ranking"?[["Countries","All observed countries"],["Order",q.direction==="ascending"?"Lowest to highest":"Highest to lowest"],["Date scope",display(isLead(q.metric)?"lead_period":"period",q.period||"all")]]:
       step.kind==="comparison"?[["Compare by",fieldNames[q.dimension]||label(q.dimension)],["Groups (first is baseline)",q.values.join(" → ")],["Date scope",display(isLead(q.metric)?"lead_period":"period",q.filters[isLead(q.metric)?"lead_period":"period"]||"all")],...Object.entries(q.filters).filter(([k])=>!["period","lead_period"].includes(k)).map(([k,v])=>[fieldNames[k]||label(k),display(k,v)])]:
       Object.entries(q).filter(([k])=>k!=="metric").map(([k,v])=>[fieldNames[k]||label(k),display(k,v)]);
     if(!fields.length)add(box,"p","All available records; no additional filters.");
     for(const [k,v] of fields){const tr=add(tbl,"tr");add(tr,"th",k);add(tr,"td",String(v))}
     add(box,"p","Other filters unrestricted; independent calculation.","muted");
   }
   const actions=add(box,"div",undefined,"prompts");pendingReview=actions;
   const approve=add(actions,"button","Confirm all operations","primary");approve.type="button";
   const reject=add(actions,"button","Reject plan");reject.type="button";
   approve.addEventListener("click",()=>{if(busy||pendingReview!==actions)return;actions.remove();finishReview();add(box,"p","Scope submitted by user.");ask({composite:r.query.composite},"Confirmed plan for: "+question)});
   reject.addEventListener("click",()=>{if(busy||pendingReview!==actions)return;actions.remove();finishReview();updateContext(null);add(box,"p","Rejected. No calculation run.");el("status").textContent="Ready."});
   return;
 }
 if(r.query.ranking){
   const q=r.query.ranking;
   const tbl=add(box,"table");
   for(const [k,v] of [["Metric",metricLabels[q.metric]||label(q.metric)],["Country scope",r.ranking_scope.values.join(", ")],["Country definition",isLead(q.metric)?"Lead country":"Billing country"],["Order",q.direction==="ascending"?"Lowest to highest":"Highest to lowest"],["Dates",r.ranking_scope.date_label]]){const tr=add(tbl,"tr");add(tr,"th",k);add(tr,"td",v)}
   const actions=add(box,"div",undefined,"prompts");pendingReview=actions;
   const approve=add(actions,"button","Confirm ranking","primary");approve.type="button";
   const reject=add(actions,"button","Reject ranking");reject.type="button";
   approve.addEventListener("click",()=>{if(busy||pendingReview!==actions)return;actions.remove();finishReview();add(box,"p","Scope submitted by user.");ask({ranking:q},"Confirmed ranking for: "+question)});
   reject.addEventListener("click",()=>{if(busy||pendingReview!==actions)return;actions.remove();finishReview();updateContext(null);add(box,"p","Rejected. No calculation run.");el("status").textContent="Ready."});
   return;
 }
 if(r.query.plan){
   for(const [i,q] of r.query.plan.entries()){
     add(box,"h2","Operation "+(i+1)+" · "+(metricLabels[q.metric]||label(q.metric)));
     add(box,"p","Snapshot: "+(isLead(q.metric)?cfg.lead_as_of:cfg.as_of)+" (GST)");
     const scope={...q};delete scope.metric;
     const names={market:"Billing country",lead_country:"Lead country",forecast_category:"Forecast category",period:"Close-date period",lead_period:"Lead creation cohort",lead_source:"Lead source",lead_group_by:"Breakdown",priority:"Review priority",flag:"Review flag"};
     const tbl=add(box,"table");
     for(const [k,v] of Object.entries(scope)){const tr=add(tbl,"tr");add(tr,"th",names[k]||label(k));add(tr,"td",k==="period"?(periodLabels[v]||v):k==="lead_period"?({all:"All captured creation dates",this_month:"This month through capture",last_month:"Previous calendar month"}[v]||v):v)}
     if(!Object.keys(scope).length)add(box,"p","All available records · no additional filters.","muted");
     else add(box,"p","Other filters: unrestricted. No implied join.","muted");
   }
   const actions=add(box,"div",undefined,"prompts");pendingReview=actions;
   const approve=add(actions,"button","Confirm all operations","primary");approve.type="button";
   const reject=add(actions,"button","Reject plan");reject.type="button";
   approve.addEventListener("click",()=>{if(busy||pendingReview!==actions)return;actions.remove();finishReview();add(box,"p","Scope submitted by user.");ask({plan:r.query.plan},"Confirmed plan for: "+question)});
   reject.addEventListener("click",()=>{if(busy||pendingReview!==actions)return;actions.remove();finishReview();updateContext(null);add(box,"p","Rejected. No calculation run.");el("status").textContent="Ready."});
   return;
 }
 const tbl=add(box,"table");
 const c=r.query.comparison;
 const metric=c?c.metric:r.query.metric;
 const fields=[["Metric",metricLabels[metric]||label(metric)]];
 const leadLabels={lead_country:"Lead country (not sales territory)",lead_source:"Lead source",lead_owner_id:"Lead owner ID",lead_period:"Creation-date cohort (GST)",lead_group_by:"Breakdown"};
 const leadPeriods={all:"All creation dates through capture",this_month:"This calendar month through capture",last_month:"Previous calendar month"};
 if(c){fields.push(["Compare by",leadLabels[c.dimension]||scopeLabels[c.dimension]||label(c.dimension)],["Groups in order",c.values.join(" → ")],["Baseline",c.values[0]],["Date scope",isLead(metric)?(leadPeriods[c.filters.lead_period||"all"]||c.filters.lead_period):(periodLabels[c.filters.period||"all"]||c.filters.period)],["Common filters",Object.entries(c.filters).filter(([k])=>!["period","lead_period"].includes(k)).map(([k,v])=>(leadLabels[k]||scopeLabels[k]||label(k))+" = "+v).join(" · ")||"None — all other available records"])}
 else for(const [key,name] of Object.entries(isLead(r.query.metric)?leadLabels:scopeLabels)){
   if(r.query.metric==="duplicate_screen"||(["priority","flag"].includes(key)&&r.query.metric!=="review_queue"))continue;
   const value=key==="lead_period"?leadPeriods[r.query[key]||"all"]:key==="period"?(periodLabels[r.query[key]||"all"]||r.query[key]):(key==="probability_operator"?(opLabels[r.query[key]]||"Any — no filter"):(r.query[key]||"Any — no filter"));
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
function showComparisonChart(parent,c){
 const groups=c.groups;
 const numbers=groups.map(g=>g.raw_value===null?null:Number(g.raw_value));
 // No bars for invalid or negative amounts; preserve the exact table.
 if(numbers.some(v=>v!==null&&(!Number.isFinite(v)||v<0))||!numbers.some(v=>v!==null))return;
 const rate=c.unit==="percentage_points";
 if(rate&&numbers.some(v=>v!==null&&v>100))return;
 const max=rate?100:Math.max(0,...numbers.filter(v=>v!==null));
 const fig=add(parent,"figure",undefined,"compare-visual");
 add(fig,"h3",label(c.metric)+" · "+label(c.dimension));
 for(const [i,g] of groups.entries()){
   const row=add(fig,"div",undefined,"chart-row");const heading=add(row,"div",undefined,"chart-label");
   add(heading,"span",g.group+(i===0?" (baseline)":""));add(heading,"strong",g.value);
   if(numbers[i]!==null){const track=add(row,"div",undefined,"chart-track");track.setAttribute("aria-hidden","true");
     const fill=add(track,"div",undefined,"chart-fill"+(i===0?" baseline":""));fill.style.width=(max?numbers[i]/max*100:0)+"%";
   }
 }
 add(fig,"figcaption",rate?"Zero to 100% scale. Unavailable values have no bar.":"Zero-based scale; largest displayed value fills the bar. Unavailable values have no bar.","chart-caption");
}
function show(question,r,parent=el("turns")){const turn=add(parent,"article",undefined,"turn");add(turn,"p",question,"question");add(turn,"p",r.answer,"answer "+(r.status==="unavailable"?"unavailable":""));
 add(turn,"small","Source: "+(r.snapshot_label||r.as_of+" (GST)")+" · "+r.source+" · "+r.status.toUpperCase());
 if(r.interpreter)add(turn,"p","Interpretation: "+r.interpreter,"muted");
 if(r.status==="confirmation_required"){showProposal(turn,question,r);return;}
 if(r.results){for(const [i,result] of r.results.entries())show("Operation "+(i+1)+" · "+label(result.query.metric||result.query.ranking?.metric||result.query.comparison?.metric||"analysis"),result,turn);for(const note of r.limitations)add(turn,"p",note,"muted");return;}
 if(r.query){const q=add(turn,"details");add(q,"summary","Query scope");add(q,"pre",JSON.stringify(r.query,null,2))}
 if(r.metrics){const m=add(turn,"details");add(m,"summary",r.currency?"Calculated metrics (minor units: 100 = 1 currency unit)":"Calculated lead metrics");add(m,"pre",JSON.stringify(r.metrics,null,2))}
 if(r.ranking){
   const g=r.ranking;const tbl=add(turn,"table");const head=add(tbl,"tr");for(const k of ["Rank","Country","Value",isLead(g.metric)?"Leads":"Opportunities"])add(head,"th",k);
   for(const item of g.groups){const tr=add(tbl,"tr");for(const v of [item.rank??"Unranked",item.group,item.value,item.count])add(tr,"td",String(v))}
   const fig=add(turn,"figure",undefined,"compare-visual");add(fig,"h3","Country ranking · "+label(g.metric));
   const vals=g.groups.map(x=>x.raw_value===null?null:Number(x.raw_value));const max=g.unit==="percentage_points"?100:Math.max(0,...vals.filter(v=>v!==null));
   for(const [i,item] of g.groups.entries()){const row=add(fig,"div",undefined,"chart-row");const heading=add(row,"div",undefined,"chart-label");add(heading,"span",item.group);add(heading,"strong",item.value);if(vals[i]!==null){const track=add(row,"div",undefined,"chart-track");track.setAttribute("aria-hidden","true");const fill=add(track,"div",undefined,"chart-fill");fill.style.width=(max?vals[i]/max*100:0)+"%"}}
   add(fig,"figcaption",g.unit==="percentage_points"?"Scale: 0–100%.":"Zero-based scale; largest available value fills the bar.","chart-caption");
 }
 if(r.comparison){showComparisonChart(turn,r.comparison);const table=add(turn,"table");const head=add(table,"tr");for(const col of ["Group","Value","Difference from baseline"])add(head,"th",col);for(const g of r.comparison.groups){const tr=add(table,"tr");for(const val of [g.group,g.value,g.difference_from_first])add(tr,"td",val)}const d=add(turn,"details");add(d,"summary","Full metrics by group");add(d,"pre",JSON.stringify(r.comparison.groups,null,2))}
 if(r.history){const h=r.history;add(turn,"h2","Pipeline movement · "+h.previous_date+" to "+h.current_date);add(turn,"p",h.days+" days between captures; not necessarily a calendar week.","muted");const table=add(turn,"table");const head=add(table,"tr");for(const col of ["Movement","Opportunities","Change"])add(head,"th",col);for(const item of h.rows){const tr=add(table,"tr");for(const v of [item.label,item.count,item.change])add(tr,"td",String(v))}if(h.review_change){const risk=h.review_change;add(turn,"h2","High-priority review movement");add(turn,"p",risk.summary,"answer");add(turn,"p",risk.limitation,"muted");const detail=add(turn,"details");add(detail,"summary","Review movement evidence · "+risk.evidence.length+" changed records");if(!risk.evidence.length)add(detail,"p","No high-priority membership, amount or flag changes observed.");else{const tbl=add(add(detail,"div",undefined,"tablewrap"),"table");const header=add(tbl,"tr");for(const col of ["Opportunity ID","Transition","Previous priority","Current priority","Previous flags","Current flags","Affected value change (minor units)"])add(header,"th",col);for(const row of risk.evidence){const tr=add(tbl,"tr");for(const v of [row.opportunity_id,label(row.transition),label(row.previous_priority),label(row.current_priority),row.previous_flags===null?"Not available":row.previous_flags.map(label).join("; ")||"None",row.current_flags===null?"Not available":row.current_flags.map(label).join("; ")||"None",String(row.delta_minor_units)])add(tr,"td",v)}const raw=add(detail,"details");add(raw,"summary","Full review movement records");add(raw,"pre",JSON.stringify(risk.evidence,null,2));}}else add(turn,"p","Review movement unavailable: earlier advanced fields were not captured.","muted");const brief=add(turn,"details");add(brief,"summary","Leadership briefing and review actions");add(brief,"pre",h.brief);const extra=add(turn,"details");add(extra,"summary","Forecast cohort, date changes and observed closure evidence");add(extra,"pre",JSON.stringify({forecast_evidence:h.forecast_evidence,close_date_pushes:h.close_date_pushes,observed_closures:h.observed_closures},null,2));}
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
async function ask(body,question){if(busy)return;if(pendingReview){el("status").textContent="Confirm or reject the pending suggestion first.";pendingReview.scrollIntoView({block:"nearest"});return;}if(body.question!==undefined)body={...body,context:history};setBusy(true);el("status").textContent="Checking verified data…";try{const response=await fetch("/ask",{method:"POST",headers:{"Content-Type":"application/json","X-Analyst-Token":cfg.token},body:JSON.stringify(body)});const data=await response.json();if(!response.ok)throw Error(data.error||"Query failed");show(question,data);updateContext(data);el("status").textContent=pendingReview?"Confirm or reject the suggestion before continuing.":"Ready.";if(pendingReview)pendingReview.scrollIntoView({block:"nearest"});else el("turns").lastElementChild?.scrollIntoView({block:"nearest"});}catch(e){updateContext(null);el("status").textContent="Query could not be completed: "+e.message}finally{setBusy(false);if(pendingReview)pendingReview.querySelector("button").focus({preventScroll:true});else el("question").focus({preventScroll:true})}}
el("planQuestion").hidden=!cfg.local_enabled;
el("planQuestion").addEventListener("click",()=>{const q=el("question").value.trim();if(q)ask({plan_question:q},q)});
el("toolQuestion").addEventListener("click",()=>{const q=el("question").value.trim();if(q)ask({tool_question:q},q)});
el("askForm").addEventListener("submit",e=>{e.preventDefault();const q=el("question").value.trim();if(q)ask({question:q},q)});
el("queryForm").addEventListener("submit",e=>{e.preventDefault();const q={};for(const [key,s] of Object.entries(selects))if(!s.disabled&&s.value)q[key]=s.value;ask({query:q},"Structured query: "+Object.entries(q).map(([k,v])=>label(k)+" = "+label(v)).join(" · "))});
const derivedMetric=el("derivedMetric"),derivedCountry=el("derivedCountry");
for(const [key,item] of Object.entries(cfg.derived))add(derivedMetric,"option",item.label).value=key;
function derivedCountries(){derivedCountry.replaceChildren();add(derivedCountry,"option","All captured countries").value="";for(const country of cfg.derived[derivedMetric.value].countries)add(derivedCountry,"option",country).value=country}
if(Object.keys(cfg.derived).length){derivedMetric.addEventListener("change",derivedCountries);derivedCountries();}else{el("derivedPanel").hidden=true;}
el("derivedForm").addEventListener("submit",e=>{e.preventDefault();if(!cfg.derived[derivedMetric.value])return;const q={metric:derivedMetric.value};if(derivedCountry.value)q.country=derivedCountry.value;ask({derived:q},cfg.derived[q.metric].label+" · "+(q.country||"All captured countries"))});
const selectionMetric=el("selectionMetric"),targetMetric=el("targetMetric");
for(const [key,value] of Object.entries(cfg.dependent))add(selectionMetric,"option",value).value=key;
function dependentTargets(){targetMetric.replaceChildren();for(const [key,value] of Object.entries(cfg.dependent))if(key!==selectionMetric.value)add(targetMetric,"option",value).value=key}
if(Object.keys(cfg.dependent).length){selectionMetric.addEventListener("change",dependentTargets);dependentTargets()}else el("dependentPanel").hidden=true;
el("dependentForm").addEventListener("submit",e=>{e.preventDefault();if(!cfg.dependent[selectionMetric.value]||!cfg.dependent[targetMetric.value])return;const q={select_metric:selectionMetric.value,direction:el("selectionDirection").value,target_metric:targetMetric.value};ask({dependent:q},"Select "+(q.direction==="descending"?"highest":"lowest")+" "+cfg.dependent[q.select_metric]+" country, then "+cfg.dependent[q.target_metric])});
el("compareForm").addEventListener("submit",e=>{e.preventDefault();if(!cmp.metric.value||!cmp.dimension.value||!cmp.first.value||cmp.first.value===cmp.second.value){el("status").textContent="Choose two distinct available groups.";return}const request={metric:cmp.metric.value,dimension:cmp.dimension.value,values:[cmp.first.value,cmp.second.value],filters:{}};ask({comparison:request},"Compare "+label(request.metric)+": "+request.values.join(" versus "))});
el("clear").addEventListener("click",()=>{if(busy)return;el("turns").replaceChildren();finishReview();updateContext(null);el("status").textContent="Ready.";el("question").focus({preventScroll:true})});
</script></body></html>"""

if __name__ == "__main__":
    raise SystemExit(main())
