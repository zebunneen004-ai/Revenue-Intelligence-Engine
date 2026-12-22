"""Standalone synthetic forecast replay. All estimates and scores come from Python."""
import json


def render(data):
    payload = {
        "panels": [{**p, "rows": [{k: v for k, v in row.items()
                    if k not in ("model", "level", "policy", "width", "score")}
                    for row in p["rows"]]} for p in data["panels"]],
        "evidence": data["evidence"],
    }
    text = json.dumps(payload, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    return PAGE.replace("__DATA__", text)


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>60-day forecast review · Revenue Intelligence</title>
<style>
*{box-sizing:border-box}
:root{--ink:#18222d;--sub:#526170;--line:#dce1e6;--red:#b62339;--green:#006c5a}
body{margin:0;background:#f4f6f8;color:var(--ink);font:14px/1.45 "Segoe UI",Arial,sans-serif;font-variant-numeric:tabular-nums}
main,nav{width:min(1180px,94%);margin:auto}
header{background:var(--ink);color:white}
nav,.flex,.brand,.controls{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap}
nav{padding:15px 0}
.brand{font-size:18px;font-weight:700;letter-spacing:-.4px}
.mark{display:flex;align-items:flex-end;margin-right:10px;transform:skew(-12deg);padding-left:3px}
.mark i{width:7px;background:#ff5264;height:13px}
.mark i+i{height:20px;margin-left:3px}.mark i:last-child{height:27px}
.tag,.kicker{font-size:11px;font-weight:bold;letter-spacing:1.5px;text-transform:uppercase}
.tag{color:#e0e6ec}.kicker{color:var(--red)}
main{padding:24px 0 45px}
h1,h2,p{margin:0}h1{font-size:clamp(24px,3vw,32px);line-height:1.2;letter-spacing:-1px;margin:5px 0}
h2{font-size:19px;letter-spacing:-.5px}p,small,label,summary{color:var(--sub)}small,label{font-size:12px}
button,select{color:var(--ink);font:inherit;font-size:14px;border:1px solid #bcc6cf;border-radius:7px;padding:8px 10px;background:white;max-width:100%}
button,select,summary{cursor:pointer;font-weight:600}
button:hover,button[aria-pressed=true]{background:#e9eef3}
:focus{outline:3px solid #1366b2;outline-offset:1px}
label{font-weight:600;margin:4px 0 4px 10px}
select{display:block;margin-top:4px}
.cards,.panels{display:grid;gap:16px;margin:18px 0 16px;grid-template-columns:repeat(3,minmax(0,1fr))}
.panels{grid-template-columns:minmax(0,2.1fr) minmax(300px,1fr);margin:0 0 16px}
article,details{border:1px solid var(--line);background:white;border-radius:12px;padding:19px;min-width:0;overflow-wrap:anywhere}
.cards article{padding:14px 19px}
.cards p{font-weight:600}.number{font-size:clamp(24px,2.4vw,30px);letter-spacing:-1px;font-weight:700;margin:1px 0}
.good{color:var(--green)}.bad{color:var(--red)}
.legend{font-size:12px;color:var(--sub);margin:7px 0}
.legend b{display:inline-block;margin:0 11px 0 0;font-weight:500}
.legend i{display:inline-block;width:14px;height:4px;margin-right:6px;vertical-align:middle}
#chart{height:242px;cursor:crosshair}svg{display:block}
#step{width:100%;margin:12px 0 5px;accent-color:var(--red);cursor:pointer}
#nextMiss{font-size:12px;color:var(--red);border-color:#e4c1c6}
#when{width:100%;margin-bottom:9px}
.line{padding:7px 0;border-bottom:1px solid #edf0f2}
.line strong{font-size:15px}
#status{padding:10px 12px;border-radius:8px;background:#edf7f4;margin:12px 0 8px;font-weight:bold}
#status.bad{background:#fdf0f1}#sample{font-size:13px}
#proof{padding:0;border:0;margin:10px 0 0;font-size:13px}
#proof p{margin-top:6px}
#comparison{font-size:13px;margin-top:5px}
.scroll{overflow:auto;margin-top:12px}
table{width:100%;border-collapse:collapse;text-align:right;white-space:nowrap;font-size:13px}
td,th{padding:8px 10px;border-bottom:1px solid #e4e9ed}
th{background:#eff2f5;color:#455564}th:first-child,td:first-child{text-align:left}
td button{color:#1e435b;padding:2px 3px;background:transparent;border:0;font-size:13px;text-decoration:underline;text-underline-offset:3px}
tr.active{background:#ecf6f4}tr.active button{color:var(--green)}
details{margin-top:16px}details p{margin-top:10px;max-width:98ch}
@media(max-width:1050px){.controls{width:100%;justify-content:flex-start}.controls label{margin:10px 10px 0 0}}
@media(max-width:860px){.panels{grid-template-columns:1fr}.cards,.panels{gap:9px}.cards article,article{padding:14px}.tag{margin-top:6px}#chart{height:210px}}
@media(max-width:620px){.cards{grid-template-columns:1fr 1fr}.cards article:first-child{grid-column:span 2}.cards article{padding:10px}.cards small{font-size:11px}.controls label:first-child,.controls select{width:100%}.controls label{margin:7px 6px 0 0;max-width:100%}.kicker{letter-spacing:.6px}h2{font-size:17px}#nextMiss{margin:5px 0}}
</style></head>
<body><header><nav><span class="brand"><span class="mark" aria-hidden="true"><i></i><i></i><i></i></span>Revenue Intelligence</span>
<span class="tag">Synthetic backtest &nbsp; / &nbsp; Offline</span></nav></header>
<main><noscript>Open this report with JavaScript enabled.</noscript>
<div class="flex"><div><div class="kicker">60-day revenue &nbsp; / &nbsp; AED</div><h1>How reliable was the forecast?</h1></div>
<div class="controls"><label>Forecast model<select id="model"></select></label>
<label>Target coverage<select id="level"><option value="80">80%</option><option value="90">90%</option></select></label>
<label>Error history<select id="policy"><option value="expanding">Expanding</option><option value="frozen">First 12 weeks</option></select></label></div></div>
<section class="cards" aria-live="polite">
<article><p>Actuals inside the range</p><div id="hits" class="number"></div><small id="misses"></small></article>
<article><p>Average range width</p><div id="width" class="number"></div><small id="other"></small></article>
<article><p>Mean absolute error</p><div id="mae" class="number"></div><small id="difference"></small></article>
</section>
<section class="panels">
<article><div class="flex"><h2>Weekly forecasts and outcomes</h2><button id="nextMiss">Next miss →</button></div>
<div class="legend"><b><i style="background:#c0dfd8;height:10px"></i>Range</b><b><i style="background:#007462"></i>Forecast</b><b><i style="background:#18222d"></i>Actual</b><b><span class="bad">◆</span> Outside range</b></div>
<div id="chart" role="img" aria-label="Forecast ranges and realized revenue by week. Use the slider for exact values."></div>
<input id="step" type="range" min="0" step="1" aria-label="Inspect a forecast date">
<p id="hint">Select a date or use the arrow keys on the slider to inspect a forecast.</p>
</article>
<article id="focus"><div class="flex"><h2>Inspect a forecast</h2><small>AED</small></div>
<select id="when" aria-label="Forecast issued on"></select>
<div aria-live="polite"><div class="flex line">Point forecast<strong id="point"></strong></div>
<div class="flex line">Lower bound<strong id="low"></strong></div>
<div class="flex line">Upper bound<strong id="high"></strong></div>
<div class="flex line">Actual after 60 days<strong id="actual"></strong></div>
<div id="status"></div><p id="sample"></p></div>
<details id="proof"><summary>Trace this range</summary><p id="calculation"></p><p id="adjustment"></p></details></article>
</section>
<article><div class="flex"><h2>Model comparison</h2><small id="scope"></small></div>
<p id="comparison">Select a model to inspect it. Lower interval scores reward narrower ranges and penalize misses.</p>
<div class="scroll" tabindex="0" role="region" aria-label="Model scores">
<table><thead><tr><th>Forecast model</th><th>Mean error (absolute)</th><th>Inside</th><th>Below</th><th>Above</th><th>Mean width</th><th>Interval score</th></tr></thead><tbody id="table"></tbody></table>
</div></article>
<details id="sensitivity"><summary>What changes when the 60-day windows do not overlap?</summary>
<p id="slices"></p><p>Each group scores every ninth Friday from a different starting date, so dates within a group are 63 days apart. Groups share history. These small samples show sensitivity to timing and cannot establish a reliable probability.</p></details>
<details><summary>Method and limits</summary>
<p>Each Friday estimates revenue won over the next 60 days from that date’s open deals. The archive contains simulated outcomes. This is a retrospective replay. Overlapping windows share opportunities and outcomes, so never sum the weekly actuals or assume independent trials.</p>
<p>Only errors whose full 60 days have elapsed can set the range. Expanding uses every eligible error. First 12 weeks freezes the error sample. The median correction updates the point forecast under both policies, using only eligible stage-rate errors. All methods are scored on identical dates.</p>
<p>For n eligible absolute errors, sort them and use rank ceil((n + 1) × target coverage). Subtract and add that error to the forecast, with a lower bound of zero. Overlapping windows and changing deal mixes mean target coverage is a goal, with no guaranteed probability for an individual forecast.</p>
<p>The interval score adds the width to a penalty for distance outside the range. That penalty is 10 times the miss distance at 80% and 20 times at 90%. Compare scores at the same target. Summary figures are rounded. The JSON ledger uses integer fils.</p>
</details></main>
<script type="application/json" id="data">__DATA__</script>
<script>
"use strict";
const $=id=>document.getElementById(id);
const {panels,evidence}=JSON.parse($("data").textContent);
const models=[...new Set(panels.map(p=>p.model))];
const money=n=>(n/100).toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2});
const millions=n=>(n/1e8).toFixed(2)+"M";
const pct=s=>(s.inside*100/s.dates).toFixed(1)+"%";
const put=(id,value)=>$(id).textContent=value;
const stamp=s=>new Date(s+"T00:00:00Z").toLocaleDateString("en-GB",{day:"numeric",month:"short",year:"numeric",timeZone:"UTC"});
models.forEach(m=>$("model").add(new Option(m,m)));
panels[0].rows.forEach((r,i)=>$("when").add(new Option(stamp(r.date),i)));
let index=panels[0].rows.length-1, active;
$("step").max=index;
function chart(){
  const rows=active.rows, box=$("chart"), w=box.clientWidth, h=box.clientHeight;
  if(!w)return;
  const left=47,right=10,top=16,bottom=h-31;
  const lo=Math.min(...rows.map(r=>Math.min(r.actual,r.low)))/1e8;
  const hi=Math.max(...rows.map(r=>Math.max(r.actual,r.high)))/1e8;
  const unit=Math.max(1,Math.ceil((hi-lo)/4));
  const floor=Math.floor(lo/unit)*unit, limit=Math.max(floor+unit,Math.ceil(hi/unit)*unit);
  const x=i=>left+i*(w-left-right)/Math.max(1,rows.length-1);
  const y=n=>top+(limit-n/1e8)*(bottom-top)/(limit-floor);
  let svg='<svg width="100%" height="100%" aria-hidden="true">';
  function line(x1,y1,x2,y2,c){
    svg+='<line x1="'+x1+'" x2="'+x2+'" y1="'+y1+'" y2="'+y2+'" stroke="'+c+'"/>';
  }
  function label(x,y,t,anchor){
    svg+='<text x="'+x+'" y="'+y+'" fill="#526170" text-anchor="'+anchor+'" font-size="11">'+t+'</text>';
  }
  for(let n=floor;n<=limit;n+=unit){
    const yy=y(n*1e8);
    line(left,yy,w-right,yy,"#dfe6e9");label(left-7,yy+4,n+"M","end");
  }
  const pts=key=>rows.map((r,i)=>x(i)+","+y(r[key]));
  svg+='<polygon points="'+pts("high").concat(pts("low").reverse()).join(" ")+'" fill="#c0dfd8" opacity=".74"/>';
  for(const [key,c] of [["point","#007462"],["actual","#18222d"]]){
    svg+='<polyline fill="none" points="'+pts(key).join(" ")+'" stroke="'+c+'" stroke-width="2.2" stroke-linejoin="round"/>';
  }
  line(x(index),top,x(index),bottom,"#8b2737");
  rows.forEach((r,i)=>{
    if(r.outcome!=="inside"){
      svg+='<path transform="translate('+x(i)+' '+y(r.actual)+')" d="M0 -5 L5 0 L0 5 L-5 0Z" fill="#bc243b" stroke="white"/>';
    }
    if(i===index)svg+='<circle cx="'+x(i)+'" cy="'+y(r.actual)+'" r="5" fill="#18222d" stroke="#fff" stroke-width="2"/>';
  });
  const stops=w<450?2:4;
  for(let k=0;k<=stops;k++){
    const i=Math.round(k*(rows.length-1)/stops);
    label(x(i),h-7,stamp(rows[i].date).split(" ").slice(0,2).join(" "),k===0?"start":k===stops?"end":"middle");
  }
  box.innerHTML=svg+"</svg>";
}
function inspect(i){
  index=i;
  const r=active.rows[i], e=evidence.find(e=>e.date===r.date);
  $("when").value=i;$("step").value=i;$("step").setAttribute("aria-valuetext",stamp(r.date));
  for(const key of ["point","low","high","actual"])put(key,money(r[key]));
  const inside=r.outcome==="inside";
  $("status").className=inside?"good":"bad";
  put("status",inside?"Inside the range":money(Math.max(r.low-r.actual,r.actual-r.high))+" "+r.outcome+" range");
  put("sample",r.n+" mature errors set the range. The latest input forecast was issued "+stamp(r.last_input)+" and matured "+stamp(r.mature_through)+".");
  const ranked=evidence.slice(0,r.n).map(e=>[Math.abs(e.actual-e.points[active.model]),e.date]).sort((a,b)=>a[0]-b[0]);
  put("calculation","Rank "+r.rank+" of "+r.n+" gives a radius of AED "+money(r.radius)+" from the forecast issued "+stamp(ranked[r.rank-1][1])+". The selected outcome matured "+stamp(e.mature)+".");
  put("adjustment",active.model===models[6]?"Median adjustment from "+e.mature_count+" mature stage errors was AED "+money(e.median_adjustment)+".":"");
  chart();
}
function draw(){
  const group=panels.filter(p=>p.level===Number($("level").value)&&p.policy===$("policy").value);
  active=group.find(p=>p.model===$("model").value);
  const s=active.summary, base=group[0].summary;
  const other=panels.find(p=>p.model===active.model&&p.level===active.level&&p.policy!==active.policy);
  $("sensitivity").hidden=s.dates<18;
  put("slices","Outcomes inside the range by starting week · "+active.nonoverlap_slices.map(g=>g.inside+"/"+g.dates).join("  ·  "));
  put("hits",pct(s)+" · "+s.inside+"/"+s.dates);
  put("misses",s.below+" below and "+s.above+" above · "+active.level+"% target");
  put("width",millions(s.width));put("other",millions(other.summary.width)+" with "+(other.policy==="frozen"?"first 12 weeks":"expanding history"));
  put("mae",millions(s.mae));put("difference",active.model===models[0]?"Historical stage benchmark":s.mae===base.mae?"Equal to stage benchmark":millions(Math.abs(s.mae-base.mae))+(s.mae>base.mae?" above":" below")+" stage error");
  put("scope",s.dates+" shared dates · "+stamp(active.rows[0].date)+" – "+stamp(active.rows[s.dates-1].date));
  $("nextMiss").disabled=s.inside===s.dates;
  put("nextMiss",s.inside===s.dates?"No misses":"Next miss →");
  $("table").innerHTML="";
  for(const p of group){
    const row=$("table").insertRow(), m=p.summary, button=document.createElement("button");
    if(p===active)row.className="active";
    button.textContent=p.model;
    button.onclick=()=>{$("model").value=p.model;draw();$("model").focus();};
    row.insertCell().appendChild(button);
    for(const value of [millions(m.mae),pct(m),m.below,m.above,millions(m.width),millions(m.score)])row.insertCell().textContent=value;
  }
  inspect(index);
}
$("nextMiss").onclick=()=>{
  for(let i=1;i<=active.rows.length;i++){
    const j=(index+i)%active.rows.length;
    if(active.rows[j].outcome!=="inside"){inspect(j);break;}
  }
};
$("chart").onclick=event=>{
  const box=$("chart").getBoundingClientRect();
  const ratio=Math.min(1,Math.max(0,(event.clientX-box.left-47)/(box.width-57)));
  inspect(Math.round(ratio*(active.rows.length-1)));
};
$("step").oninput=()=>inspect(Number($("step").value));
$("when").onchange=()=>inspect(Number($("when").value));
for(const key of ["model","level","policy"])$(key).onchange=draw;
window.addEventListener("resize",chart);draw();
</script></body></html>"""
