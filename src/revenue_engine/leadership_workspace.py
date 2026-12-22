"""Offline historical leadership workspace; no network or external assets."""
from __future__ import annotations

from collections import Counter
from html import escape

from .commercial_brief import money, percent
from .weekly_movement import LABELS


def render_workspace(result):
    from .leadership_brief import render
    m = result["movement"]
    c = result["commit_best_case"]
    cur = m["currency"]
    demo = result["source"] == "fictional_demo"
    def e(value):
        return escape(str(value if value is not None else "—"), quote=True)
    def cash(value):
        return money(value, cur)
    def change(value):
        return ("+" if value > 0 else "−" if value < 0 else "") + cash(abs(value))
    def table(headers, rows):
        head = "".join(f"<th scope='col'>{e(h)}</th>" for h in headers)
        body = "".join("<tr>" + "".join(f"<td>{e(v)}</td>" for v in row) + "</tr>" for row in rows)
        if not body:
            body = f"<tr><td colspan='{len(headers)}'>No matching records.</td></tr>"
        return "<div class='tablewrap'><table><thead><tr>"+head+"</tr></thead><tbody>"+body+"</tbody></table></div>"
    def disclosure(title, content):
        return "<details><summary>"+e(title)+"</summary>"+content+"</details>"
    def metric(label, value, note):
        return f"<div class='metric'><small>{e(label)}</small><strong>{e(value)}</strong><p>{e(note)}</p></div>"
    def delta_note(value, base):
        return change(value)+" ("+(("+" if value>0 else "−" if value<0 else "")+percent(abs(value),base) if base else "N/A")+")"
    counts = Counter(r["movement"] for r in m["evidence"])
    additions = sum(m["movement_cents"][k] for k in ("newly_observed_open","reopened","amount_increase"))
    won = [r for r in result["observed_open_to_closed"] if r["status"]=="won"]
    cards = "".join([metric("Closing open pipeline",cash(m["closing_pipeline_cents"]),delta_note(m["net_change_cents"],m["opening_pipeline_cents"])),
        metric("Commit + Best Case · "+result["target_month"],cash(c["closing_minor_units"]),delta_note(c["delta_minor_units"],c["opening_minor_units"])),
        metric("Gross pipeline additions",cash(additions),"Before reductions"),metric("Observed won",cash(sum(r["current_amount_minor_units"] for r in won)),f"{len(won)} {'deal' if len(won)==1 else 'deals'} · current amounts, not booked revenue")])
    moves = m["movement_cents"]
    scale = max([abs(v) for v in moves.values()] + [1])
    bars = []
    for key,label in LABELS.items():
        value = moves[key]
        width = abs(value)*10000//scale/100
        side = "negative" if value<0 else "positive"
        bars.append(f"<div class='barrow'><span>{e(label)} ({counts[key]})</span><div class='track'><div class='{side}' style='width:{width}%'></div></div><strong>{e(change(value))}</strong></div>")
    evidence = table(["Opportunity ID","Movement","Prior open","Current open","Change"],
        [(r["opportunity_id"],LABELS[r["movement"]],cash(r["opening_cents"]),cash(r["closing_cents"]),change(r["delta_cents"])) for r in m["evidence"]])
    cohort = table(["Opportunity ID","Reason","Previous category","Current category","Previous close","Current close","Change"],
        [(r["opportunity_id"],r["reason"].replace("_"," "),r["previous_category"],r["current_category"],r["previous_close"],r["current_close"],change(r["delta"])) for r in c["evidence"]])
    slips = table(["Opportunity ID","Previous close","Current close","Days pushed","Crossed month","Current amount"],
        [(r["opportunity_id"],r["previous_close"],r["current_close"],r["days_pushed"],"Yes" if r["crossed_month"] else "No",cash(r["current_amount_minor_units"])) for r in result["close_date_pushes"]])
    outcomes = table(["Opportunity ID","Observed outcome","Prior open","Current amount"],
        [(r["opportunity_id"],r["status"],cash(r["prior_open_minor_units"]),cash(r["current_amount_minor_units"])) for r in result["observed_open_to_closed"]])
    brief = render(result)
    highlights = brief.split("## Key highlights\n\n",1)[1].split("\n\n## Observed closures",1)[0]
    followup = brief.split("## Management follow-up\n\n",1)[1].split("\n\n## Reconciliation",1)[0]
    closure_text = brief.split("## Observed closures\n\n",1)[1].split("\n\n## Management follow-up",1)[0]
    source = "FICTIONAL HISTORICAL DEMONSTRATION — not Salesforce history." if demo else "Synthetic Salesforce captures — not production data."
    email = ("Subject: Commercial review | "+m["previous_date"]+" to "+m["current_date"]+"\n\nHi team,\n\n"
             +source+"\n\nA few points to highlight:\n\n"+highlights+"\n\nObserved closures:\n"+closure_text
             +"\n\nSuggested follow-up:\n"+followup+"\n\nKind regards")
    paragraphs = "".join("<p>"+e(line)+"</p>" for line in highlights.splitlines())
    actions = "".join("<li>"+e(line.removeprefix("- "))+"</li>" for line in followup.splitlines())
    limits = "".join("<li>"+e(x)+"</li>" for x in result["limitations"])
    return """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Revenue Intelligence | Historical review</title><style>
*{box-sizing:border-box}body{margin:0;background:#f1f5f9;color:#18283a;font:15px/1.6 system-ui,sans-serif}
header{background:#122d47;color:white;padding:28px max(24px,calc((100vw - 1180px)/2))}header h1{margin:4px 0;font-size:30px}header p{margin:0;color:#d2dce5}
main{max-width:1220px;margin:auto;padding:24px}section,.metric{background:white;border:1px solid #dbe4ed;border-radius:12px;padding:18px;margin-bottom:16px}
.notice{border-left:4px solid #b47718;background:#fff;padding:12px 16px;margin-bottom:18px;font-weight:700}.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.metric strong{display:block;font-size:clamp(17px,2vw,25px);overflow-wrap:anywhere}.metric p,small{color:#576b7d;font-size:13px}.metric p{margin:4px 0}h2{font-size:20px;margin:0 0 12px}
.barrow{display:grid;grid-template-columns:1.4fr 1fr 1fr;gap:12px;align-items:center;margin:12px 0}.barrow strong{text-align:right}.track{background:#e5edf2;height:12px;border-radius:6px;overflow:hidden}.positive,.negative{height:100%;border-radius:6px}.positive{background:#16877f}.negative{background:#b44e51}
.tablewrap{overflow:auto;max-height:420px}table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:9px;border-bottom:1px solid #e5edf2;text-align:left;white-space:nowrap}th{background:#edf3f8;position:sticky;top:0}details{margin:14px 0}summary{cursor:pointer;font-weight:700;color:#125c69}textarea{width:100%;min-height:360px;resize:vertical;font:inherit;padding:14px;border:1px solid #c5d1df;border-radius:6px}footer{color:#576b7d;font-size:13px} @media(max-width:800px){.metrics{grid-template-columns:1fr 1fr}.barrow{grid-template-columns:1fr 1fr}.track{display:none}main{padding:14px}}
</style></head><body><header><small style="color:#b7d9d6">Revenue Intelligence Engine / V2</small><h1>Historical commercial review</h1><p>"""+e(m["previous_date"])+" to "+e(m["current_date"])+"""</p></header><main>
<div class="notice">"""+e(source)+"""</div><div class="metrics">"""+cards+"""</div>
<section><h2>Executive highlights</h2>"""+paragraphs+"""<h2>Management follow-up</h2><ul>"""+actions+"""</ul></section>
<section><h2>Pipeline movement</h2><p>Bar lengths show magnitude; signs indicate direction.</p>"""+ "".join(bars)+"""<p><strong>Reconciled: """+e(cash(m["opening_pipeline_cents"])+" + net movement ("+change(m["net_change_cents"])+") = "+cash(m["closing_pipeline_cents"]))+"""</strong></p>"""+disclosure("View movement evidence",evidence)+"""</section>
<section><h2>Fixed-month Commit + Best Case</h2><p><strong>"""+e(result["target_month"]+": "+cash(c["opening_minor_units"])+" to "+cash(c["closing_minor_units"])+" ("+change(c["delta_minor_units"])+")")+"""</strong></p>"""+disclosure("View forecast movement evidence",cohort)+disclosure("View later closing dates",slips)+disclosure("View observed closures",outcomes)+"""</section>
<section><h2>Leadership email draft</h2><p>Review and edit before copying into email. Nothing is sent automatically.</p><textarea aria-label="Editable leadership email draft">"""+e(email)+"""</textarea></section>
<section><h2>Definitions and limitations</h2><ul>"""+limits+"""</ul></section><footer>Offline historical workspace. Separate from the current commercial dashboard.</footer></main></body></html>"""
