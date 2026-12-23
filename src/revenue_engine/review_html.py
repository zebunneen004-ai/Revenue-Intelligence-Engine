"""Offline display adapter. Keep amounts exact across the Python/JS boundary."""
from copy import deepcopy
import json
from .weighted_bridge import DRIVERS, rounded


def render(report):
    data = deepcopy(report)
    data["labels"] = DRIVERS
    for pair in data["records"].values():
        for deal in filter(None, pair):
            deal["amount"] = str(deal["amount"])
    for v in data["views"]:
        for e in [v["start"], v["end"]]:
            del e["ticks"]
            e["open"] = str(e["open"])
            if e["weighted"] is not None:
                e["weighted"] = str(e["weighted"])
        v["high"]["amount"] = str(v["high"]["amount"])
        v["open_delta"] = str(v["open_delta"])
        if v["drivers"] is not None:
            v["weighted_delta"] = str(v["weighted_delta"])
            v["exit_split"] = {k: str(z) for k, z in v["exit_split"].items()}
            for d in v["drivers"]:
                del d["ticks"]
                d["amount"] = str(d["amount"])
        for row in v["rows"]:
            effects = row["effects"]
            row["net"] = None if effects is None else str(rounded(sum(effects.values())))
            if effects is not None:
                row["effects"] = {k: str(rounded(val)) for k, val in effects.items()}
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    return PAGE.replace("__PAYLOAD__", payload)


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Pipeline review · Revenue Intelligence</title>
<style>
*{box-sizing:border-box}
:root{--ink:#18222d;--sub:#526170;--line:#dce1e6;--red:#b62339;--green:#006c5a}
body{margin:0;background:#f4f6f8;color:var(--ink);font:14px/1.45 "Segoe UI",Arial,sans-serif;font-variant-numeric:tabular-nums}
main,nav{width:min(1180px,94%);margin:auto}
header{background:var(--ink);color:white}
nav,.flex,.controls,.brand{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
nav{padding:15px 0}
.brand{font-size:18px;font-weight:700;letter-spacing:-.4px}
.mark{display:flex;align-items:flex-end;margin-right:10px;transform:skew(-12deg);padding-left:3px}
.mark i{width:7px;background:#ff5264;height:13px}
.mark i+i{height:20px;margin-left:3px}.mark i:last-child{height:27px}
.tag,.kicker{font-size:11px;font-weight:bold;letter-spacing:1.5px;text-transform:uppercase}
.tag{color:#e0e6ec}.kicker{color:var(--red)}
main{padding:26px 0 45px}
h1,h2,p{margin:0}h1{font-size:clamp(24px,3vw,34px);line-height:1.2;letter-spacing:-1.1px;margin-top:5px}
h2{font-size:19px;letter-spacing:-.5px}p,small,.muted{color:var(--sub)}small{font-size:12px}
button,input,select{color:inherit;font:inherit;border:1px solid #bcc6cf;border-radius:7px;padding:9px 12px;background:white;max-width:100%}
button,select,summary{cursor:pointer;font-weight:600}
button:hover,button[aria-pressed=true]{background:#e9eef3}
:focus-visible{outline:3px solid #1366b2;outline-offset:1px}
#scope{min-width:205px;font-size:14px;margin-top:5px;display:block}
.cards,.panels{display:grid;gap:16px;margin:20px 0 16px;grid-template-columns:repeat(3,minmax(0,1fr))}
.panels{grid-template-columns:minmax(0,1.8fr) minmax(0,1fr);margin:0 0 16px}
article,details{border:1px solid var(--line);background:white;border-radius:12px;padding:20px;min-width:0;overflow-wrap:anywhere}
.cards article{padding:16px 20px}
.cards p{font-weight:600}.number{font-size:clamp(24px,2.4vw,32px);letter-spacing:-1px;font-weight:700;margin:3px 0}
.up{color:var(--green)}.down{color:var(--red)}
.note{font-size:13px;margin:4px 0 12px}
.driver{width:100%;border:0;display:grid;grid-template-columns:153px 1fr minmax(100px,auto);text-align:left;gap:12px;align-items:center;padding:7px 5px}
.driver b{text-align:right}.driver small{font-weight:400;margin-left:5px}
.track{height:21px;display:block;position:relative;background:linear-gradient(90deg,transparent 49.7%,#b9c3cc 49.7%,#b9c3cc 50.3%,transparent 50.3%)}
.track i{height:13px;position:absolute;top:4px;border-radius:3px;background:#128875;left:50%}
.track i.neg.win{background:#5b7286}.track i.neg{background:#ce3d50;left:auto;right:50%}
.sum{border-top:1px solid var(--line);padding:13px 5px 0;margin-top:10px;font-weight:bold;font-size:16px}
#queue button{display:block;width:100%;text-align:left;padding:12px;margin-top:10px;border-color:var(--line)}
#queue small{display:block;margin-top:4px;font-weight:400;font-size:13px}
#queue b{color:var(--red);float:right}
#queue p{font-size:13px;margin-top:13px}
#pages[hidden]{display:none}#pages{margin:10px 0}button:disabled{color:var(--sub);cursor:default}#proof{scroll-margin-top:12px}#affected{display:block;font-size:16px;color:var(--ink);margin-top:8px}
.scroll{overflow:auto;max-height:490px;margin-top:12px}
table{border-collapse:collapse;width:100%;text-align:left;white-space:nowrap;font-size:13px}
td,th{padding:10px;border-bottom:1px solid var(--line)}
th{position:sticky;top:0;background:#eff2f5;color:#425363}td small{display:block}
#filter,input{font-size:13px}#filter{margin-right:6px}
details{margin-top:16px}details p{margin-top:10px;max-width:98ch}
#split{font-size:15px;margin-top:10px;color:var(--ink)}#split b{color:#185e58}#scopeLabel{font-size:12px;font-weight:600;color:var(--sub)}
@media(max-width:860px){
.kicker{font-size:10px;letter-spacing:.7px}.tag{margin-top:5px}#scopeLabel{margin-top:8px}.cards,.panels{grid-template-columns:1fr}.cards,.panels{gap:9px}.cards article,article{padding:14px}
.driver{grid-template-columns:minmax(105px,1.5fr) 1fr minmax(72px,auto);font-size:12px;gap:5px;padding:9px 0}
.driver small{margin:0 0 0 3px}#filter{margin-bottom:6px}.controls,#filter,input,#scopeLabel,#scope{width:100%}
}
@media print{body{background:white}.scroll{max-height:none;overflow:visible}table{white-space:normal;font-size:9px}td,th{padding:4px}tr,article:not(#proof){break-inside:avoid}}
</style></head><body>
<header><nav><div class="brand"><span class="mark" aria-hidden="true"><i></i><i></i><i></i></span>Revenue Intelligence</div>
<span id="tag" class="tag"></span></nav></header>
<main><noscript>Open this file in a browser with JavaScript enabled.</noscript>
<div class="flex"><div><div class="kicker" id="dates"></div><h1 id="headline"></h1></div>
<label id="scopeLabel">Review scope<select id="scope"></select></label></div>
<p id="split" aria-live="polite"></p>
<section class="cards" id="cards" aria-live="polite"></section>
<section class="panels">
<article><div class="flex"><h2>What moved weighted pipeline?</h2><small id="check"></small></div>
<p class="note">Select a driver to inspect its deals. A deal can contribute to two drivers.</p>
<div id="bridge"></div></article>
<article><h2>Manager review</h2><p class="note">Inspect these lists before the next pipeline call.</p><div id="queue"></div></article>
</section>
<article id="proof"><div class="flex"><h2 tabindex="-1" id="evidence">Deal evidence</h2><div class="controls">
<select id="filter" aria-label="Evidence filter"></select><input type="search" placeholder="Find deal, market or owner" aria-label="Search evidence" id="search"></div></div>
<div aria-live="polite"><strong id="affected"></strong><p class="note" id="matches"></p></div>
<div id="pages" class="flex" hidden>
<button id="prevPage">← Previous</button><span aria-live="polite" id="pageRange"></span><button id="nextPage">Next →</button>
</div>
<div class="scroll" role="region" aria-label="Opportunity changes" tabindex="0">
<table><thead><tr><th>Deal / owner</th><th>Billing country</th><th>Opening / CRM %</th><th>Closing / CRM %</th><th>Weighted effects</th><th>Net weighted</th><th>Close date / next step</th></tr></thead><tbody id="rows"></tbody></table>
</div></article>
<details><summary>How to read the numbers</summary>
<p>CRM-weighted value sums open amounts multiplied by recorded probabilities. These probabilities are uncalibrated. The result does not predict booked revenue. A missing probability blocks the affected total and its bridge. Zero is a valid probability.</p>
<p>For deals open at both dates in scope, the size effect uses the amount change times the average probability. The probability effect uses the probability change times the average amount. This splits their interaction equally. The ledger retains exact values. Displayed effects round independently to minor units.</p>
<p>Newly observed may include changes in visibility. Missing deals require investigation. Won and lost remove prior weighted value from open pipeline. Scope transfers enter at closing value or leave at opening value. Market means account billing country. Owner IDs can change.</p>
<p>High priority means overdue or missing a recorded next step in Commit or Best Case. The separate due list includes all open categories without a next step from today through day 30. These are review flags. A later close date is a change between two observations. Intermediate changes and the causes of movement are unknown. The source may be incomplete.</p>
<p id="source"></p></details>
<details id="fileNotes" hidden><summary>Notes about these files</summary><ul id="noteList"></ul></details>
</main>
<script type="application/json" id="data">__PAYLOAD__</script>
<script>
"use strict";
const $=id=>document.getElementById(id), data=JSON.parse($("data").textContent);
const esc=s=>String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
const abs=n=>n<0n?-n:n;
function cash(x,signed=false){
  if(x===null)return "Unavailable";
  const n=BigInt(x), m=abs(n), cents=m%100n;
  return (n<0n?"−":signed&&n>0n?"+":"")+(m/100n).toLocaleString("en-US")+(cents?"."+String(cents).padStart(2,"0"):"");
}
const color=x=>x===null?"":BigInt(x)>0n?"up":BigInt(x)<0n?"down":"";
const delta=x=>'<b class="'+color(x)+'">'+cash(x,true)+'</b>';
const share=(a,b)=>BigInt(b)===0n?"Share unavailable":(Number((BigInt(a)*1000n+BigInt(b)/2n)/BigInt(b))/10).toFixed(1)+"% of open value";
const direction=x=>x===null?"is unavailable":BigInt(x)>0n?"rose":BigInt(x)<0n?"fell":"held steady";
const synthetic=["offline_demo","scale_demo"].includes(data.source);
$("tag").textContent=synthetic?"Synthetic demo   /   Offline":"Synthetic captures   /   Private";
const exported=data.source==="csv_export";
if(exported)$("tag").textContent="Your export   /   Private";
if(data.source==="scale_demo")$("tag").textContent="Synthetic scale test   /   Offline";
$("source").textContent=synthetic?"Generated example using fictional accounts and owners.":exported?"Built in the browser from two CSV exports. This file contains your deal data, so share it with care.":"Operator-confirmed comparable synthetic captures. Keep these files private. No source completeness guarantee.";
(data.notes||[]).forEach(n=>{const li=document.createElement("li");li.textContent=n;$("noteList").append(li);});
$("fileNotes").hidden=!data.notes?.length;
$("dates").textContent="Pipeline review   /   "+data.previous+"   →   "+data.current+(exported?"":" GST")+"   /   "+data.currency;
data.views.forEach((v,i)=>$("scope").add(new Option((i?v.kind==="market"?"Market · ":"Owner · ":"")+v.name,i)));
let v,lists;
function selectList(key){
  $("filter").value=key;$("search").value="";evidence();
  $("evidence").focus({preventScroll:true});$("proof").scrollIntoView();
}
function draw(){
  v=data.views[$("scope").value];
  const a=v.start,b=v.end;
  $("headline").textContent="Open pipeline "+direction(v.open_delta)+" · Weighted value "+direction(v.weighted_delta);
  const split=v.exit_split;
  $("split").innerHTML=!split?"Weighted change unavailable until probability coverage is complete.":
    (v.drivers.some(d=>d.key==="won")?
      "<b>Won deals left open pipeline</b> &nbsp;"+data.currency+" "+cash(split.won,true)+
      " &nbsp; · &nbsp; All other movements &nbsp;"+data.currency+" "+cash(split.other,true)+
      (BigInt(split.rounding)!==0n?" · Rounding "+cash(split.rounding,true):""):"");
  function card(label,amount,line){
    return '<article><p>'+label+'</p><div class="number">'+cash(amount)+'</div>'+line+'</article>';
  }
  $("cards").innerHTML=card("Open pipeline",b.open,delta(v.open_delta)+" · "+b.count+" open deal"+(b.count===1?"":"s"))+
    card("CRM-weighted pipeline",b.weighted,delta(v.weighted_delta)+" · "+b.covered+"/"+b.count+" probabilities")+
    card("High-priority open value",v.high.amount,"<b>"+v.high.count+" deal"+(v.high.count===1?"":"s")+"</b> · "+share(v.high.amount,b.open));
  $("check").textContent=v.drivers?"✓ Reconciled to both dates":"Incomplete coverage";
  const scale=(v.drivers||[]).reduce((m,d)=>abs(BigInt(d.amount))>m?abs(BigInt(d.amount)):m,1n);
  $("bridge").innerHTML=v.drivers===null?
    "<p>Weighted change withheld. Probability coverage was "+a.covered+"/"+a.count+" at opening and "+b.covered+"/"+b.count+" at closing.</p>":
    v.drivers.map(d=>{
      const width=Number(abs(BigInt(d.amount))*5000n/scale)/100;
      const value=d.key==="won"?"<b>"+cash(d.amount,true)+"</b>":delta(d.amount);
      return '<button class="driver" data-list="'+d.key+'"><span>'+d.label+' <small>'+d.count+'</small></span>'+
        '<span class="track"><i class="'+(d.key==="won"?"neg win":BigInt(d.amount)<0n?"neg":"")+'" style="width:'+width+'%"></i></span>'+value+'</button>';
    }).join("")+(v.drivers.length?"":"<p>No weighted movements in this scope.</p>")+
    (v.rounding?'<div class="flex">Display rounding '+delta(v.rounding)+'</div>':"")+
    '<div class="flex sum">Net weighted change '+delta(v.weighted_delta)+'</div>'+
    '<small>Opening '+cash(a.weighted)+' &nbsp; → &nbsp; Closing '+cash(b.weighted)+'</small>';
  const actions=[
    ["high","High priority","Check overdue dates and missing next steps.",(r,x,y)=>r.inside[1]&&y.high],
    ["due","Due without a next step","Due today through day 30 in any category. Review largest first.",(r,x,y)=>r.inside[1]&&y.due_without_step],
    ["push","Close date moved later","Confirm the revised timing with each owner.",(r,x,y)=>r.inside[1]&&x?.status==="open"&&y.close>x.close],
    ["absent","No longer visible","Check visibility before inferring a loss.",(r,x,y)=>!y],
    ["gap","Missing probability","Resolve gaps before comparing totals.",(r,x,y)=>r.effects===null]
  ];
  lists=new Map([["all",["All deals",v.rows]]]);
  $("queue").innerHTML=actions.map(([key,title,desc,test])=>{
    const rows=v.rows.filter(r=>test(r,...data.records[r.id]));
    lists.set(key,[title,rows]);
    if(key==="gap"&&!rows.length)return "";
    return '<button data-list="'+key+'"><b>'+rows.length+' →</b>'+title+'<small>'+desc+'</small></button>';
  }).join("")+"<p>Lists may overlap. A won deal leaves the open pipeline. Its prior weighted value does not measure booked revenue.</p>";
  for(const d of v.drivers||[]){
    if(d.key!=="missing")lists.set(d.key,[d.label,v.rows.filter(r=>Object.prototype.hasOwnProperty.call(r.effects,d.key))]);
  }
  $("filter").options.length=0;
  lists.forEach(([label,rows],k)=>$("filter").add(new Option(label+" ("+rows.length+")",k)));
  document.querySelectorAll("[data-list]").forEach(btn=>btn.onclick=()=>selectList(btn.dataset.list==="missing"?"absent":btn.dataset.list));
  $("search").value="";evidence();
}
const pageSize=50;
let offset=0;
function evidence(start=0){
  const key=$("filter").value, query=$("search").value.toLowerCase().trim();
  const [label,list]=lists.get(key);
  const rows=query?list.filter(r=>[r.id,...data.records[r.id].flatMap(d=>d?[d.owner,d.market]:[])].some(s=>s.toLowerCase().includes(query))):list.slice();
  const score=r=>["high","push","due"].includes(key)?BigInt(data.records[r.id][1].amount):abs(BigInt(r.effects?.[key]??r.net??0));
  const scores=new Map(rows.map(r=>[r,score(r)]));
  rows.sort((a,b)=>scores.get(a)>scores.get(b)?-1:scores.get(a)<scores.get(b)?1:0);
  offset=Math.min(Math.max(0,start),Math.max(0,Math.floor((rows.length-1)/pageSize)*pageSize));
  $("pages").hidden=rows.length<=pageSize;
  $("prevPage").disabled=offset===0;
  $("nextPage").disabled=offset+pageSize>=rows.length;
  $("pageRange").textContent=(offset+1)+"–"+Math.min(offset+pageSize,rows.length)+" of "+rows.length;
  const opened=rows.filter(r=>r.inside[1]);
  const affected=opened.reduce((total,r)=>total+BigInt(data.records[r.id][1].amount),0n);
  $("affected").textContent=data.currency+" "+cash(affected)+" open in selection · "+opened.length+" open deal"+(opened.length===1?"":"s")+" · "+share(affected,v.end.open);
  $("matches").textContent=v.name+" · "+label+" · "+rows.length+" of "+list.length+" shown · Selection reflects closing scope. Filters leave the totals above unchanged.";
  document.querySelectorAll("[data-list]").forEach(btn=>btn.setAttribute("aria-pressed",(btn.dataset.list==="missing"?"absent":btn.dataset.list)===key));
  const transition=(x,y)=>x&&y&&x!==y?esc(x)+" → "+esc(y):esc(y||x);
  function endpoint(d,inside){
    if(!d)return "Unobserved";
    if(!inside)return d.status==="open"?"Outside scope":"Closed "+esc(d.status);
    return cash(d.amount)+"<small>"+(d.rate===null?"No probability":d.rate/1000000+"%")+"</small>";
  }
  if(!$("pages").hidden){
    $("matches").textContent=v.name+" · "+label+" · "+rows.length+" of "+list.length+" match · Selection totals cover all matching pages in closing scope.";
  }
  $("rows").innerHTML=rows.slice(offset,offset+pageSize).map(r=>{
    const [x,y]=data.records[r.id];
    const effects=r.effects===null?"Unavailable":Object.entries(r.effects).map(([k,z])=>data.labels[k]+" "+delta(z)).join("<br>")||"Unchanged";
    const dates=transition(x?.close,y?.close)+(y?"":" (prior)");
    const next=r.inside[1]?esc(y.category)+" · "+(y.next===null?"Not provided":y.next?"Recorded":"Missing"):"Outside closing scope";
    return "<tr><td><strong>"+esc(r.id)+"</strong><small>"+transition(x?.owner,y?.owner)+"</small></td><td>"+transition(x?.market,y?.market)+
      "</td><td>"+endpoint(x,r.inside[0])+"</td><td>"+endpoint(y,r.inside[1])+"</td><td>"+effects+"</td><td>"+delta(r.net)+
      "</td><td>"+dates+"<small>"+next+"</small></td></tr>";
  }).join("")||'<tr><td colspan="7">No matching deals in this scope.</td></tr>';
  document.querySelector(".scroll").scrollTop=0;
}
$("prevPage").onclick=()=>evidence(offset-pageSize);
$("nextPage").onclick=()=>evidence(offset+pageSize);
$("scope").onchange=draw;
$("filter").onchange=()=>evidence();
$("search").oninput=()=>evidence();
draw();
</script></body></html>"""
