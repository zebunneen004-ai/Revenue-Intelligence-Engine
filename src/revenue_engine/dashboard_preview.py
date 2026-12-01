"""Generate a fully offline, interactive dashboard QA preview from validated BI exports.

NOT a .pbix or Power BI Desktop replacement. This preview uses the exact CSV
exports that are meant to be imported into Power BI.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from plotly.offline import get_plotlyjs

MODELS = [
    ("Raw in-window pipeline", "baseline_1_raw_inwindow_revenue"),
    ("Fixed stage weighting", "baseline_2_stage_weighted_revenue"),
    ("Historical stage rates", "baseline_3_hist_stage_revenue"),
    ("Forecast category", "baseline_4_forecast_category_revenue"),
    ("Simple logistic", "baseline_5_stage_age_logit_revenue"),
    ("Rich CRM logistic", "candidate_logit_calibrated_revenue"),
]
DIMS = [("all", None), ("region", "region"), ("segment", "segment"),
        ("product", "product"), ("rep", "rep_id")]


def build_payload(project_dir: Path) -> dict:
    powerbi = project_dir / "powerbi"
    fact = pd.read_csv(powerbi / "data" / "FactOpportunitySnapshot.csv", low_memory=False)
    audit = pd.read_csv(powerbi / "data" / "WeeklyModelAudit.csv")
    required = ["opportunity_id", "snapshot_date", "amount", "realized_revenue_60",
                "won_within_60", "stage_age_days", "stage", "close_date_in_window_60"]
    required += [c for _, c in MODELS]
    missing = sorted(set(required) - set(fact.columns))
    if missing:
        raise ValueError(f"Missing required BI columns: {missing}")
    if fact.duplicated(["opportunity_id", "snapshot_date"]).any():
        raise ValueError("Duplicated opportunity-week rows would double count the dashboard")
    if len(fact) != 89939:
        # A different checkpoint is fine, but the recorded row count must remain truthful.
        print(f"Note: import contains {len(fact):,} snapshot rows")
    stages = sorted(fact["stage"].unique().tolist())
    for stage in stages:
        fact[f"n_stage_{stage}"] = (fact["stage"] == stage).astype(int)
    fact["stale_90"] = (fact["stage_age_days"] >= 90).astype(int)
    fact["in_window"] = fact["close_date_in_window_60"].astype(int)
    fact["simple_sqerr"] = (
        fact["baseline_5_stage_age_logit_prob"] - fact["won_within_60"]
    ) ** 2
    fact["rich_sqerr"] = (
        fact["candidate_logit_calibrated_prob"] - fact["won_within_60"]
    ) ** 2

    # Independent crosscheck against the existing 60 x 6 snapshot/model audit.
    stage_names = [name for name, _ in MODELS]
    for name, col in MODELS:
        agg = fact.groupby("snapshot_date", sort=True)[col].sum().to_numpy()
        exp = audit.loc[audit["model_name"] == name].sort_values("snapshot_date")["forecast_aed"].to_numpy()
        if len(agg) != len(exp) or not np.allclose(agg, exp, rtol=0, atol=0.02):
            raise AssertionError(f"Forecast aggregation does not match WeeklyModelAudit: {name}")
    actual = fact.groupby("snapshot_date", sort=True)["realized_revenue_60"].sum().to_numpy()
    expected_actual = audit.loc[audit["model_name"] == stage_names[0]].sort_values("snapshot_date")["actual_aed"].to_numpy()
    if not np.allclose(actual, expected_actual, rtol=0, atol=0.02):
        raise AssertionError("Actual revenue differs from independent weekly audit")

    sums = ["amount", "realized_revenue_60", "won_within_60", "stale_90", "in_window",
            "simple_sqerr", "rich_sqerr"] + [f"n_stage_{s}" for s in stages]
    sums += [col for _, col in MODELS]
    grouped = []
    for dimension, column in DIMS:
        if column is None:
            f = fact.assign(__category__="All")
        else:
            f = fact.assign(__category__=fact[column].fillna("(Missing)").astype(str))
        g = f.groupby(["snapshot_date", "__category__"], sort=True, observed=True)
        sums_df = g[sums].sum().reset_index()
        counts = g.size().rename("rows").reset_index()
        sums_df = sums_df.merge(counts, on=["snapshot_date", "__category__"], validate="one_to_one")
        for d in sums_df.to_dict(orient="records"):
            grouped.append({
                "t": d["snapshot_date"], "d": dimension, "c": d["__category__"],
                "n": int(d["rows"]), "won": int(d["won_within_60"]),
                "p": round(float(d["amount"]), 2),
                "a": round(float(d["realized_revenue_60"]), 2),
                "stale": int(d["stale_90"]),
                "in": int(d["in_window"]),
                "sq": [round(float(d["simple_sqerr"]), 7), round(float(d["rich_sqerr"]), 7)],
                "s": [int(d[f"n_stage_{s}"]) for s in stages],
                "f": [round(float(d[c]), 2) for _, c in MODELS],
            })

    # Verify all per-stage/region etc. partitions sum back to the full fact, week by week.
    full = {(r["t"]): r for r in grouped if r["d"] == "all"}
    for dim, _ in DIMS[1:]:
        for date in full:
            rows = [r for r in grouped if r["d"] == dim and r["t"] == date]
            assert sum(r["n"] for r in rows) == full[date]["n"], (dim,date,"count")
            assert abs(sum(r["a"] for r in rows) - full[date]["a"]) < 0.05, (dim,date,"actual")
            for i in range(len(MODELS)):
                assert abs(sum(r["f"][i] for r in rows) - full[date]["f"][i]) < 0.10, (dim,date,i)

    olist = powerbi / "olist"
    def as_records(p):
        out = pd.read_csv(p).replace({np.nan: None})
        return json.loads(out.to_json(orient="records"))
    real = {
        "models": as_records(olist / "OlistModelMetrics.csv"),
        "sources": as_records(olist / "OlistLeadSourceSummary.csv"),
        "cohorts": as_records(olist / "OlistCohortRates.csv"),
    }
    dates = sorted(full)
    return {
        "version": "phase6-dashboard-preview-v1",
        "notice": "Synthetic revenue forecasts and real Olist recorded lead conversions are separate studies.",
        "models": [name for name, _ in MODELS],
        "stages": stages,
        "dates": dates,
        "dimensions": {dim: sorted(set(r["c"] for r in grouped if r["d"] == dim)) for dim, _ in DIMS},
        "synthetic": grouped,
        "olist": real,
        "checks": {
            "n_snapshot_rows": len(fact), "n_weeks": len(dates),
            "n_distinct_opportunities": int(fact.opportunity_id.nunique()),
            "n_audit_rows": len(audit),
            "reconciled": True,
        },
    }


_HTML = r'''<!doctype html>
<html lang="en"><head><meta charset="UTF-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Revenue Intelligence Engine • Dashboard preview</title>
<style>
:root{--bg:#f4f7fb;--card:#fff;--ink:#101c2d;--muted:#586b7e;--line:#e2e9f1;--navy:#102b42;--teal:#087e87;--cobalt:#3169cb;--amber:#bc6922}
*{box-sizing:border-box}body{margin:0;background:var(--bg);font:14px/1.5 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink)}
.shell{display:grid;grid-template-columns:234px minmax(0,1fr);min-height:100vh}.side{background:var(--navy);color:#e2f5f7;padding:25px 18px;position:sticky;top:0;height:100vh}.brand{display:flex;gap:11px;align-items:center;font-weight:750;font-size:16px;letter-spacing:-.3px;margin:4px 6px 32px}.logo{width:36px;height:36px;border-radius:12px;background:#087e87;display:grid;place-items:center;color:white;font-weight:800}.side small{font-size:10px;letter-spacing:1.7px;color:#8caab9;display:block;margin:22px 13px 9px}.nav{display:flex;align-items:center;gap:10px;padding:12px 13px;border-radius:9px;color:#aec8d5;cursor:pointer;font-weight:600;margin:5px 0;user-select:none}.nav.active{color:#fff;background:#1e455d}.nav:hover{background:#21445a}.nav .num{font-size:11px;color:#75bec5;margin-left:auto}.side-note{margin-top:34px;border:1px solid #35566a;padding:13px;border-radius:11px;color:#b8cbd2;font-size:12px}
main{padding:26px clamp(18px,2.8vw,44px) 38px;max-width:1700px;width:100%;margin:auto}.top{display:flex;gap:14px;align-items:flex-start;justify-content:space-between;margin-bottom:22px;flex-wrap:wrap}h1{font-size:27px;letter-spacing:-.9px;margin:0 0 3px}p.sub{color:var(--muted);margin:0;font-size:13px}.pill{border:1px solid #c9d9e4;background:#fff;border-radius:30px;padding:6px 12px;color:#25475c;font-size:12px;font-weight:650}.controls{display:flex;gap:14px;flex-wrap:wrap;background:white;border:1px solid var(--line);border-radius:13px;padding:15px 17px;margin-bottom:19px}.control{min-width:150px;flex:1;max-width:250px}.control label{display:block;color:var(--muted);font-size:11px;font-weight:700;margin-bottom:6px;letter-spacing:.2px}select{width:100%;border:1px solid #d6e1eb;background:white;border-radius:8px;padding:9px 10px;color:#243547;font-size:13px;outline:none}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:15px;margin-bottom:16px}.kpi{border:1px solid var(--line);background:white;padding:18px 20px;border-radius:13px;min-width:0}.kpi .over{color:#64778b;font-size:11px;font-weight:750;letter-spacing:.4px;text-transform:uppercase}.kpi .val{font-size:27px;letter-spacing:-.8px;font-weight:760;margin-top:8px;line-height:1.25;white-space:nowrap}.kpi .foot{color:#64778b;font-size:11px;margin-top:4px}.grid{display:grid;grid-template-columns:minmax(0,1.7fr) minmax(280px,1fr);gap:15px}.card{border:1px solid var(--line);background:#fff;border-radius:13px;overflow:hidden;padding:18px;min-width:0}.card h3{margin:0;font-size:14px}.card .detail{margin-top:3px;color:#64778b;font-size:11px}.chart{height:315px;margin-top:12px}.chart.sm{height:280px}.card-wide{grid-column:1/-1}.explain{background:#f8fafc;border-top:1px solid var(--line);padding:12px 17px;font-size:12px;color:#61748a}.notice{color:#5d6e80;font-size:12px;margin-top:16px;border-left:3px solid #8ba1b3;padding:6px 0 6px 12px}.page{display:none}.page.active{display:block}.tablewrap{overflow:auto;margin-top:12px}table{border-collapse:collapse;width:100%;font-size:12px}th{text-align:left;font-size:10px;letter-spacing:.4px;text-transform:uppercase;color:#698198;border-bottom:1px solid var(--line);padding:10px 9px}td{padding:10px 9px;border-bottom:1px solid #edf1f5}td.n{text-align:right;font-variant-numeric:tabular-nums}tr.best td{font-weight:730;color:#0c7281}.sectitle{font-size:13px;font-weight:750;margin:22px 0 12px}.brow{display:flex;align-items:center;gap:8px;margin:0 0 15px;color:#586d7c;font-size:12px}.dot{height:8px;width:8px;background:#069ba5;border-radius:50%}.real-strip{background:#fff9ee;border:1px solid #f2debd;border-radius:10px;padding:11px 14px;margin-bottom:17px;font-size:12px;color:#82561f}
@media(max-width:1120px){.kpis{grid-template-columns:repeat(2,1fr)}.grid{grid-template-columns:1fr}}@media(max-width:740px){.shell{display:block}.side{position:relative;height:auto;padding:13px;display:flex;flex-wrap:wrap;gap:5px}.brand{margin:0 15px 0 4px}.side small,.side-note{display:none}.nav{font-size:12px;padding:8px}.nav .num{display:none}main{padding:20px 13px}.kpis{grid-template-columns:repeat(2,1fr)}.kpi .val{font-size:22px}}
</style><script>__PLOTLY_JS__</script></head><body>
<div class="shell"><aside class="side"><div class="brand"><span class="logo">R</span><span>REVENUE<br>INTELLIGENCE</span></div>
<small>RESEARCH DASHBOARD</small>
<div class="nav active" data-page="executive">◉ &nbsp; Executive overview <span class="num">01</span></div>
<div class="nav" data-page="accuracy">▥ &nbsp; Forecast accuracy <span class="num">02</span></div>
<div class="nav" data-page="pipeline">◫ &nbsp; Pipeline intelligence <span class="num">03</span></div>
<div class="nav" data-page="olist">◇ &nbsp; Real-world validation <span class="num">04</span></div>
<div class="side-note"><b>Research boundaries</b><br>Synthetic AED revenue and real Olist lead conversions are two separate studies. No real customer revenue is displayed.</div>
</aside><main><header class="top"><div><h1 id="pageTitle">Executive revenue overview</h1><p class="sub" id="pageSub">60-day won revenue • 20k-opportunity synthetic universe • frozen test</p></div><div class="pill" id="headPill">SYNTHETIC • RESEARCH DEMO</div></header>
<div class="controls" id="syntheticControls"><div class="control"><label for="model">Forecasting method</label><select id="model"></select></div><div class="control"><label for="dim">Slice by</label><select id="dim"><option value="all">All opportunities</option><option value="region">Region</option><option value="segment">Segment</option><option value="product">Product</option><option value="rep">Sales rep</option></select></div><div class="control"><label for="category">Category</label><select id="category"></select></div><div class="control"><label for="date">Snapshot date</label><select id="date"></select></div></div>
<section class="page active" id="executive"><div class="kpis" id="executiveKpis"></div><div class="grid"><div class="card"><h3>Forecast vs. realized won revenue</h3><div class="detail">Weekly snapshots • each point represents a different overlapping 60-day future window</div><div class="chart" id="executiveLine"></div></div><div class="card"><h3>Forecast accuracy leaderboard</h3><div class="detail">Mean absolute error across weekly forecast dates; lower is better</div><div class="chart" id="leaderboard"></div></div><div class="card card-wide"><h3>Research interpretation</h3><div class="detail">What these outputs do — and do not — establish</div><div class="explain" id="executiveExplain" style="border:0;background:transparent;padding:10px 0 0"></div></div></div></section>
<section class="page" id="accuracy"><div class="kpis" id="accuracyKpis"></div><div class="grid"><div class="card"><h3>Weekly signed forecast errors</h3><div class="detail">Forecast minus realized 60-day revenue • zero denotes no bias</div><div class="chart" id="biasChart"></div></div><div class="card"><h3>All forecasting approaches</h3><div class="detail">Same dates, same target, same synthetic test universe</div><div class="tablewrap" id="accuracyTable"></div></div><div class="card card-wide"><div class="explain" style="border:0;background:transparent;padding:0"><b>Note:</b> Brier scores are per-deal probability metrics and are only reported for the two calibrated logistic models. Revenue MAE is calculated after aggregating by snapshot date. Adjacent 60-day targets overlap, so weekly dates are not statistically independent.</div></div></div></section>
<section class="page" id="pipeline"><div class="kpis" id="pipelineKpis"></div><div class="grid"><div class="card"><h3>Current active opportunities by stage</h3><div class="detail">Selected snapshot and commercial slice</div><div class="chart sm" id="stageChart"></div></div><div class="card"><h3>Pipeline aging and scheduling</h3><div class="detail">Stage age ≥90 days and close date scheduled within 60 days</div><div class="chart sm" id="agingChart"></div></div><div class="card card-wide"><div class="explain" style="border:0;background:transparent;padding:0"><b>Interpretation:</b> “At risk” here means aged at least 90 days in the current stage. It is a descriptive aging threshold, not a calibrated financial-risk score or a claim that contacting the deal would cause an outcome change.</div></div></div></section>
<section class="page" id="olist"><div class="real-strip"><b>Independent real-data study.</b> Olist is an anonymized marketplace seller-acquisition dataset. Outcomes are <i>recorded wins within 60 days of first contact</i>, not contract revenue or confirmed Closed Lost. No synthetic AED fields are used on this page.</div><div class="kpis" id="realKpis"></div><div class="grid"><div class="card"><h3>Recorded lead conversion: model comparison</h3><div class="detail">May 2018 test cohort • Brier score • smaller is better</div><div class="chart" id="realBrier"></div></div><div class="card"><h3>Conversion by entry cohort</h3><div class="detail">January train, February calibration, May untouched test</div><div class="chart" id="realCohorts"></div></div><div class="card card-wide"><h3>Lead origin diagnostics</h3><div class="detail">Actual recorded win rates by source on the untouched test cohort</div><div class="chart sm" id="realSource"></div></div><div class="card card-wide"><div class="explain" style="border:0;background:transparent;padding:0"><b>Data caution:</b> No recorded win is not equivalent to a verified Lost lead. Later conversion beyond the dataset's observation window may be missing. Logistic AUC and probability calibration are distinct properties, and a more complex model need not achieve better Brier score.</div></div></div></section>
<div class="notice" id="footerNotice">Offline interactive QA preview generated from Phase 5 BI CSV exports. Not a PBIX/PBIP file, not a Power BI Desktop screenshot, and not live Salesforce data.</div>
</main></div><script id="payload" type="application/json">__PAYLOAD__</script><script>
const D=JSON.parse(document.getElementById('payload').textContent);
const byId=(id)=>document.getElementById(id), $model=byId('model'),$dim=byId('dim'),$cat=byId('category'),$date=byId('date');
const COLORS={teal:'#087e87',blue:'#3169cb',navy:'#102b42',gray:'#95a6b7',amber:'#bc6922',red:'#b54849'};
const FMT={currency:(v)=>'AED '+Math.round(v).toLocaleString('en-US'),short:(v)=>'AED '+(Math.abs(v)>=1e6?(v/1e6).toFixed(2)+'M':Math.round(v).toLocaleString('en-US')),pct:(v)=> (100*v).toFixed(2)+'%',num:(v)=>Number(v).toLocaleString('en-US')};
const common={paper_bgcolor:'#fff',plot_bgcolor:'#fff',font:{family:'Inter,Segoe UI,Arial',size:11,color:'#4f6475'},margin:{l:48,r:22,t:14,b:46},showlegend:true,legend:{orientation:'h',x:0,y:1.14},xaxis:{showgrid:false,zeroline:false},yaxis:{gridcolor:'#e8eef4',zeroline:false}};
const config={displayModeBar:false,responsive:true};
function plot(id,data,layout){Plotly.react(id,data,{...common,...layout},config)}
function val(){return {m:$model.selectedIndex,d:$dim.value,c:$cat.value,t:$date.value}}
function records(v){return D.synthetic.filter(r=>r.d===v.d&&r.c===v.c)}
function kpi(label,value,note){return `<div class="kpi"><div class="over">${label}</div><div class="val">${value}</div><div class="foot">${note}</div></div>`}
function stats(rs,m){let total=0, error=0, bias=0,act=0,brier=0,n=0;for(const r of rs){let e=r.f[m]-r.a;total+=r.f[m];act+=r.a;error+=Math.abs(e);bias+=e;let k=m===4?0:m===5?1:-1;if(k>=0)brier+=r.sq[k];n+=r.n;}let w=rs.length;return {mae:w?error/w:0,bias:w?bias/w:0,avgAct:w?act/w:0,avgFore:w?total/w:0,rel:act?error/act:0,brier:n&&m>=4?brier/n:null};}
function update(){const v=val(),rs=records(v),r=rs.find(x=>x.t===v.t),ix=v.m;
if(!r)return;
const ss=stats(rs,ix), rankings=D.models.map((name,i)=>({name,i,...stats(rs,i)})).sort((a,b)=>a.mae-b.mae);
byId('executiveKpis').innerHTML=kpi('Selected week forecast',FMT.short(r.f[ix]),`Horizon: 60 days`)+kpi('Selected week actual',FMT.short(r.a),`Realized in next 60 days`)+kpi('Forecast error',FMT.short(r.f[ix]-r.a),`Signed: forecast − actual`)+kpi('Open opportunity value',FMT.short(r.p),`${FMT.num(r.n)} open deals`);
plot('executiveLine',[{type:'scatter',mode:'lines',x:rs.map(x=>x.t),y:rs.map(x=>x.a/1e6),name:'Realized',line:{color:COLORS.navy,width:2.5}},{type:'scatter',mode:'lines',x:rs.map(x=>x.t),y:rs.map(x=>x.f[ix]/1e6),name:'Forecast',line:{color:COLORS.teal,width:2.5}}],{yaxis:{title:'AED millions',gridcolor:'#e8eef4'},hovermode:'x unified',margin:{l:56,r:16,t:24,b:46}});
const top=rankings.slice(0,5).reverse();
plot('leaderboard',[{type:'bar',orientation:'h',x:top.map(x=>x.mae/1e6),y:top.map(x=>x.name),marker:{color:top.map(x=>x.i===ix?COLORS.teal:COLORS.blue)}}],{xaxis:{title:'Revenue MAE (AED million)',gridcolor:'#e8eef4'},yaxis:{automargin:true},margin:{l:138,r:12,t:25,b:45},showlegend:false});
const lead=rankings[0]; byId('executiveExplain').textContent=`Selected method: ${D.models[ix]}. Across ${rs.length} overlapping weekly snapshots, its revenue MAE is ${FMT.short(ss.mae)} (${FMT.pct(ss.rel)} of mean realized revenue). Lowest point-estimate revenue MAE in this slice: ${lead.name} (${FMT.short(lead.mae)}). Rankings are descriptive; this interactive preview does not provide an inference test for the selected slice.`;
byId('accuracyKpis').innerHTML=kpi('Mean weekly realized',FMT.short(ss.avgAct),`${rs.length} weekly dates`)+kpi('Revenue MAE',FMT.short(ss.mae),`Lower is better`)+kpi('Mean signed bias',FMT.short(ss.bias),`Positive means overforecast`)+kpi('Relative MAE',FMT.pct(ss.rel),`MAE / mean realized`);
plot('biasChart',[{type:'bar',x:rs.map(x=>x.t),y:rs.map(x=>(x.f[ix]-x.a)/1e6),marker:{color:rs.map(x=>x.f[ix]>=x.a?COLORS.amber:COLORS.blue)},name:'Signed bias'}],{showlegend:false,yaxis:{title:'AED millions',gridcolor:'#e8eef4',zeroline:true,zerolinecolor:'#a9bbc9'},margin:{l:56,r:12,t:24,b:46}});
byId('accuracyTable').innerHTML='<table><thead><tr><th>Method</th><th style="text-align:right">MAE</th><th style="text-align:right">Bias</th><th style="text-align:right">Brier</th></tr></thead><tbody>'+rankings.map((x,j)=>`<tr class="${j===0?'best':''}"><td>${x.name}</td><td class="n">${FMT.short(x.mae)}</td><td class="n">${FMT.short(x.bias)}</td><td class="n">${x.brier===null?'—':x.brier.toFixed(4)}</td></tr>`).join('')+'</tbody></table>';
byId('pipelineKpis').innerHTML=kpi('Open opportunities',FMT.num(r.n),`At chosen snapshot`)+kpi('Pipeline value',FMT.short(r.p),`Not won revenue`)+kpi('Aged ≥90 days',FMT.num(r.stale),`${FMT.pct(r.stale/Math.max(r.n,1))} of deals`)+kpi('Close date in 60d',FMT.num(r.in),`${FMT.pct(r.in/Math.max(r.n,1))} of deals`);
plot('stageChart',[{type:'bar',x:D.stages,y:r.s,marker:{color:[COLORS.blue,COLORS.teal,'#5b9ea8',COLORS.navy]}}],{showlegend:false,yaxis:{title:'Open opportunities',gridcolor:'#e8eef4'},margin:{l:45,r:12,t:24,b:45}});
plot('agingChart',[{type:'bar',x:['90d+ stage age','Close date in 60d','All open'],y:[r.stale,r.in,r.n],marker:{color:[COLORS.amber,COLORS.teal,COLORS.navy]}}],{showlegend:false,yaxis:{title:'Opportunity count',gridcolor:'#e8eef4'},margin:{l:45,r:12,t:24,b:58}});
}
const title={executive:['Executive revenue overview','60-day won revenue • 20k-opportunity synthetic universe • frozen test'],accuracy:['Forecast model accuracy','Compare business impact, systematic bias, and probability scoring'],pipeline:['Pipeline intelligence','Stage distribution, aging and close-date scheduling • synthetic data'],olist:['Independent real-world validation','Olist • recorded seller conversion within 60 days • January–May 2018']};
function page(p){for(const n of document.querySelectorAll('.page'))n.classList.toggle('active',n.id===p);for(const n of document.querySelectorAll('.nav'))n.classList.toggle('active',n.dataset.page===p);byId('pageTitle').textContent=title[p][0];byId('pageSub').textContent=title[p][1];byId('headPill').textContent=p==='olist'?'REAL OLIST • 60-DAY CONVERSION':'SYNTHETIC • RESEARCH DEMO';byId('syntheticControls').style.display=p==='olist'?'none':'flex';if(p==='olist')drawReal();else update();}
function drawReal(){const m=D.olist.models,c=D.olist.cohorts,s=D.olist.sources;
const test=c.find(x=>x.cohort==='test');byId('realKpis').innerHTML=kpi('Test-cohort leads',FMT.num(test.leads),'May 2018')+kpi('Recorded 60d wins',FMT.num(test.wins),'Not confirmed Lost for others')+kpi('Recorded win rate',FMT.pct(test.recorded_60d_rate),'Untouched test cohort')+kpi('Lowest Brier',Math.min(...m.map(x=>x.brier)).toFixed(4),'Historical lead-source rates');
const friendly={baseline_historical_prevalence:'Overall historical rate',baseline_origin_smoothed:'Historical lead-source rates',logistic_raw:'Raw logistic',logistic_calibrated:'Calibrated logistic'};
let sm=[...m].sort((a,b)=>b.brier-a.brier);
plot('realBrier',[{type:'bar',orientation:'h',x:sm.map(x=>x.brier),y:sm.map(x=>friendly[x.model]||x.model),marker:{color:sm.map(x=>x.brier===Math.min(...m.map(y=>y.brier))?COLORS.teal:COLORS.blue)}}],{showlegend:false,xaxis:{title:'Brier score',range:[0.068,0.074],gridcolor:'#e8eef4'},yaxis:{automargin:true},margin:{l:175,r:12,t:26,b:46}});
plot('realCohorts',[{type:'bar',x:c.map(x=>x.cohort),y:c.map(x=>100*x.recorded_60d_rate),text:c.map(x=>x.wins+' / '+x.leads),textposition:'outside',marker:{color:[COLORS.gray,COLORS.blue,COLORS.teal]}}],{showlegend:false,yaxis:{title:'Recorded 60-day wins (%)',gridcolor:'#e8eef4',range:[0,15]},margin:{l:45,r:12,t:26,b:46}});
let src=[...s].sort((a,b)=>b.leads-a.leads).slice(0,9).reverse();plot('realSource',[{type:'bar',orientation:'h',x:src.map(x=>100*x.observed_rate),y:src.map(x=>x.origin),name:'Observed',marker:{color:COLORS.teal}},{type:'bar',orientation:'h',x:src.map(x=>100*x.baseline_probability),y:src.map(x=>x.origin),name:'Historical baseline',marker:{color:COLORS.gray}}],{barmode:'group',xaxis:{title:'Recorded 60-day win rate (%)',gridcolor:'#e8eef4'},yaxis:{automargin:true},margin:{l:120,r:12,t:30,b:46}});
}
for(const name of D.models){let o=document.createElement('option');o.textContent=name;$model.append(o)}$model.value='Rich CRM logistic';
for(const t of D.dates){let o=document.createElement('option');o.value=t;o.textContent=t;$date.append(o)}$date.value=D.dates[D.dates.length-1];
function categories(){const d=$dim.value;$cat.innerHTML='';for(const c of D.dimensions[d]){let o=document.createElement('option');o.value=c;o.textContent=c;$cat.append(o)}update()}
$dim.addEventListener('change',categories);$model.addEventListener('change',update);$date.addEventListener('change',update);$cat.addEventListener('change',update);for(const n of document.querySelectorAll('.nav'))n.addEventListener('click',()=>page(n.dataset.page));categories();
</script></body></html>'''


def build(project_dir: Path, output: Path) -> dict:
    payload = build_payload(project_dir)
    output.parent.mkdir(parents=True, exist_ok=True)
    html = _HTML.replace("__PAYLOAD__", json.dumps(payload, separators=(",", ":"), ensure_ascii=True))
    html = html.replace("__PLOTLY_JS__", get_plotlyjs())
    output.write_text(html, encoding="utf-8")
    return payload["checks"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--project-dir", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    dest = args.output or args.project_dir / "powerbi" / "Revenue_Intelligence_Dashboard_Preview.html"
    print(json.dumps(build(args.project_dir, dest), indent=2))
    print(f"Built offline preview: {dest} ({dest.stat().st_size:,} bytes)")
