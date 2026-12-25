"""One self-contained page for the outlook. No scripts and no network access."""
from datetime import date
from html import escape

RED, GREEN, GREY, INK, SUB = "#b62339", "#006c5a", "#a5b1ba", "#18222d", "#526170"


def day(iso, year=True):
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B %Y}" if year else f"{d.day} {d:%b}"


def money(amount, currency=""):
    size = abs(amount)
    text = (f"{amount / 1e9:.2f}bn" if size >= 999.5e6 else f"{amount / 1e6:.2f}M" if size >= 999_500
            else f"{amount / 1e3:.0f}k" if size >= 1000 else f"{amount:.0f}")
    return f"{escape(currency)} {text}".strip()


def percent(x):
    return f"{100 * x:.0f}%"


def headline(d):
    if d["caution"]:
        if d["speed"] < 0.95:
            return f"Deals are moving at {percent(d['speed'])} of normal speed"
        return "Deals are picking up again after a slow spell"
    if d["speed"] < 0.85:
        return "A slow fortnight, but within the usual ups and downs"
    return "Deals are moving at a normal pace"


def large_deals(d):
    """The largest deals have their own caution, because a slowdown among a few of them barely moves the count of all deals."""
    big = d["large_deals"]
    if not big or not big["caution"]:
        return ""
    return (f'<p class="lead"><b class="bad">Large deals have slowed.</b> Deals of {money(big["from"], d["currency"])} or more made {big["moved"]} of the '
            f'{big["expected"]:.0f} moves expected in the last four weeks.'
            f'{"" if d["caution"] else " Deals as a whole look normal, so the forecast may be too high."}</p>')


def signing_stopped(d):
    """One overall speed hides a stop in the last stage alone."""
    last = d["signing"]
    if not d["caution"] or not last or not last["stopped"]:
        return ""
    name = escape(d["stages"][-1]["name"].replace("+", " + "))
    return (f'<p class="lead"><b class="bad">Signing has almost stopped.</b> {name} moved {last["moved"]} deal{"" if last["moved"] == 1 else "s"} in four weeks, '
            f'against {last["expected"]:.0f} expected, while earlier stages ran at {percent(last["others"])} of normal. '
            'These forecasts use one speed for every stage.</p>')


def scenario_rows(d):
    top = max(s["forecast"] for s in d["scenarios"]) or 1
    out = []
    for s in d["scenarios"]:
        when = ("It is back already" if s["weeks"] == 0 else f"Not before {day(d['until'])}" if s["weeks"] is None
                else f"From {day(s['normal_from'])}")
        out.append(f'<tr><th scope="row">{when}</th><td class="n">{money(s["forecast"], d["currency"])}</td>'
                   f'<td class="bar" aria-hidden="true"><i style="width:{100 * s["forecast"] / top:.1f}%"></i></td></tr>')
    return "".join(out)


def speed_chart(d):
    rows, w, h, left, base = d["weekly_speed"], 720, 190, 44, 160
    ratio = [r["moved"] / r["expected"] for r in rows]
    top = max(1.5, max(ratio))
    y = lambda v: base - v / top * 140
    step = (w - left - 8) / len(rows)
    parts = [f'<line x1="{left}" x2="{w - 8}" y1="{y(1):.1f}" y2="{y(1):.1f}" stroke="{SUB}" stroke-dasharray="4 4"/>',
             f'<text x="{left - 6}" y="{y(1) + 4:.1f}" text-anchor="end">100%</text>',
             f'<text x="{left - 6}" y="{base + 4}" text-anchor="end">0%</text>']
    for i, (r, v) in enumerate(zip(rows, ratio)):
        x = left + i * step + 3
        color = RED if r["caution"] else GREY
        parts.append(f'<rect x="{x:.1f}" y="{y(v):.1f}" width="{step - 6:.1f}" height="{max(1, base - y(v)):.1f}" rx="2" fill="{color}">'
                     f'<title>{day(r["friday"])}: {r["moved"]} moved, {r["expected"]:.0f} expected</title></rect>')
        if i % 5 == 0:
            end = i > len(rows) - 3
            parts.append(f'<text x="{x + (step - 6 if end else 0):.1f}" y="{base + 20}"{" text-anchor=" + chr(34) + "end" + chr(34) if end else ""}>'
                         f'{day(r["friday"], False)}</text>')
    return f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Deals moving forward each week as a share of normal">{"".join(parts)}</svg>'


def corrected(d):
    """Say when the forecast was scaled to fit its own history, and by how much."""
    if d["level"] == 1:
        return ""
    return (f' Over the earlier history, uncorrected forecasts ran {percent(abs(1 / d["level"] - 1))} too {"high" if d["level"] < 1 else "low"}, '
            f'so every forecast here is multiplied by {d["level"]:.2f}.')


def record_chart(d):
    rows, w, h, left, base = d["track_record"]["weeks"], 720, 200, 60, 165
    top = max(max(r["forecast"], r["actual"]) for r in rows) or 1
    x = lambda i: left + i * (w - left - 100) / max(1, len(rows) - 1)
    y = lambda v: base - v / top * 145
    parts = [f'<line x1="{left}" x2="{w - 100}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#e4e9ec"/>'
             f'<text x="{left - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{money(v)}</text>' for v in (0, top / 2, top)]
    ends = []
    for key, color, dash, name in (("forecast", GREEN, "6 4", "Forecast"), ("actual", INK, "", "Actual")):
        points = " ".join(f"{x(i):.1f},{y(r[key]):.1f}" for i, r in enumerate(rows))
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2.5" stroke-dasharray="{dash}"/>')
        ends.append([y(rows[-1][key]) + 4, color, name])
    ends.sort()
    ends[1][0] = max(ends[1][0], ends[0][0] + 16)
    parts += [f'<text x="{w - 92}" y="{v:.1f}" style="fill:{c};font-weight:700">{n}</text>' for v, c, n in ends]
    parts += [f'<text x="{x(i):.1f}" y="{base + 20}" text-anchor="middle">{day(rows[i]["friday"], False)}</text>' for i in range(0, len(rows), 4)]
    return f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Past 60-day forecasts against actual revenue">{"".join(parts)}</svg>'


def discounts(d):
    """Name a steady discount. The forecast allows for one only when it is being scaled to its own past results."""
    ratio = d["closes_at"]
    if abs(1 - ratio) < 0.05:
        return ""
    if d["level"] != 1:
        effect = "The forecast is scaled to its own past results, which already allows for this"
    elif ratio < 1:
        effect = f"The forecast does not take that off, which on its own makes it about {percent(1 / ratio - 1)} too high"
    else:
        effect = "The forecast does not add that, which on its own makes it too low"
    return (f'<p class="note"><b>Won deals close {"below" if ratio < 1 else "above"} their recorded amount.</b> They were won for '
            f'{percent(ratio)} of the amount in the CRM the week before. {effect}.</p>')


def render(d):
    cur, c = d["currency"], d["caution"]
    f, r, t, s = d["forecast"], d["scenario_range"], d["track_record"], d["sensitivity"]
    lately = d["weekly_speed"][-2:]
    moved, expected = sum(w["moved"] for w in lately), sum(w["expected"] for w in lately)
    if c:
        big = f'{money(r["low"], cur)} to {money(r["high"])}'
        small = "Wide, because it depends on when normal speed returns"
        alarm, why = '<span class="bad">Open</span>', f"Since {day(d['caution_since'])}"
        lead = "Pick the recovery date your team believes, and use that forecast. A single number would hide the main question."
    else:
        big = money(f["point"], cur)
        small = f'Planning range: {money(f["low"], cur)} to {money(f["high"])}, from recent misses'
        alarm, why = '<span class="good">Quiet</span>', "No unusual shortfall in recent weeks"
        lead = "The forecast below already allows for how fast deals are moving, how many are being lost and what won deals close for."
    plan = "" if not c else f"""
<section class="card"><h2>Expected bookings in the next 60 days, by recovery date</h2>
<p>When will deals move at normal speed again?</p>
<table><thead><tr><th scope="col">Normal speed returns</th><th scope="col" class="n">Forecast</th><td></td></tr></thead><tbody>{scenario_rows(d)}</tbody></table>
<p class="note">Each row keeps today's speed until its date, then returns to normal. The tool cannot tell you which date is right. Averaging the rows is not a forecast.
The range above runs from the lowest row to the highest, plus the forecast's usual miss of {percent(t["usual_miss"])}.
In the first weeks of a sudden stop, results can fall below it. Check the last stage under Where are deals stuck.</p></section>"""
    stages = "".join(f'<tr><th scope="row">{escape(x["name"].replace("+", " + "))}</th><td class="n">{x["open"]}</td><td class="n">{x["moved"]}</td>'
                     f'<td class="n">{x["expected"]:.0f}</td><td class="n">{percent(x["moved"] / x["expected"]) if x["expected"] >= 1 else "Too few"}</td></tr>'
                     for x in d["stages"])
    notes = d["notes"]
    remarks = [f'{notes["rows"]:,} changes read, up to {day(d["newest_change"])}.']
    remarks += [f"{notes[k]:,} {words}." for k, words in (
        ("short_rows", "rows without a deal ID or with missing columns were skipped"),
        ("blank_amounts", "changes had no amount, so the deal's previous amount was kept"),
        ("reopened", "lost deals were reopened, and each counts as a new deal from that day"),
        ("changes_after_closing", "changes after a deal had closed were ignored"),
        ("latest_amounts", "deals came with only their latest amount, so past forecasts look better than they would have at the time"),
        ("no_stage_dates", "deals had no stage dates and were left out")) if notes.get(k)]
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Revenue outlook · Revenue Intelligence</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#f4f6f8;color:{INK};font:15px/1.5 "Segoe UI",Arial,sans-serif;font-variant-numeric:tabular-nums}}
header{{background:{INK};color:white;padding:15px 0}}
.wrap{{width:min(940px,92%);margin:auto}}.between{{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}}
.brand{{font-size:18px;font-weight:700;letter-spacing:-.4px}}
.when{{color:{RED};font-weight:700;margin:34px 0 0}}
h1{{font-size:clamp(26px,4vw,38px);line-height:1.15;letter-spacing:-1.2px;margin:4px 0 10px}}
h2{{font-size:19px;letter-spacing:-.4px;margin:0 0 4px}}p{{margin:0}}.lead{{font-size:17px;color:{SUB};max-width:66ch}}
.cards{{display:grid;grid-template-columns:1.6fr 1fr 1fr;gap:14px;margin:24px 0 14px}}
.card,.cards>div{{border:1px solid #dce1e6;background:white;border-radius:12px;padding:18px 20px}}.card{{margin-bottom:14px}}
.cards b{{display:block;font-size:clamp(21px,2.6vw,28px);letter-spacing:-.8px;line-height:1.3}}
small,.note,.card>p{{color:{SUB}}}small{{font-size:13px}}.note{{font-size:13px;margin-top:12px!important}}
.good{{color:{GREEN}}}.bad{{color:{RED}}}
table{{border-collapse:collapse;width:100%;margin-top:10px}}th,td{{text-align:left;padding:9px 8px;border-bottom:1px solid #e6eaed;font-weight:400}}
thead th{{color:{SUB};font-size:13px;font-weight:600}}.n{{text-align:right;white-space:nowrap}}tbody .n{{font-weight:600}}
.bar{{width:45%}}.bar i{{display:block;height:14px;background:{GREEN};border-radius:3px}}
svg{{display:block;width:100%;height:auto;margin-top:10px}}svg text{{font-size:12px;fill:{SUB}}}
ul{{margin:8px 0 0;padding-left:20px;color:{SUB}}}footer{{color:{SUB};font-size:13px;padding:6px 0 50px}}
@media(max-width:720px){{.cards{{grid-template-columns:1fr}}.bar{{width:28%}}.scroll{{overflow-x:auto}}}}
@media print{{body{{background:white}}.card,.cards>div{{break-inside:avoid}}}}
</style></head><body>
<header><div class="wrap between"><span class="brand">Revenue Intelligence</span><span>{"Simulated example" if d["simulated"] else "Confidential"}</span></div></header>
<main class="wrap">
<p class="when">Friday {day(d["as_of"])}</p>
<h1>{headline(d)}</h1>
<p class="lead">{lead}</p>{signing_stopped(d)}{large_deals(d)}{discounts(d)}
<div class="cards">
<div><small>Expected bookings by {day(d["until"])}, from deals open now</small><b>{big}</b><small>{small}</small></div>
<div><small>Speed, last two weeks</small><b>{percent(d["speed"])}</b><small>{moved} deals moved forward, {expected:.0f} expected. Small counts are pulled toward 100%.</small></div>
<div><small>Caution</small><b>{alarm}</b><small>{why}</small></div>
</div>{plan}
<section class="card"><h2>Deals moving forward each week, against normal</h2>
<p>Normal allows for each deal's stage, how long it has waited, and the time of quarter.{" Red weeks are under caution." if any(w["caution"] for w in d["weekly_speed"]) else ""}</p>{speed_chart(d)}</section>
<section class="card"><h2>Where are deals stuck?</h2><p>The last four weeks.</p>
<div class="scroll"><table><thead><tr><th scope="col">Stage</th><th scope="col" class="n">Open now</th><th scope="col" class="n">Moved forward</th><th scope="col" class="n">Expected</th><th scope="col" class="n">Speed</th></tr></thead><tbody>{stages}</tbody></table></div></section>
<section class="card"><h2>How good were past forecasts?</h2>
<p>These are rebuilt today from the history, not saved at the time. The last {t["forecasts"]} whose 60 days are over missed by {percent(t["average_error"])} on average.{corrected(d)}</p>{record_chart(d)}</section>
<section class="card"><h2>Before you rely on this</h2><ul>
<li>With about {s["expected_moves_per_week"]:.0f} deals expected to move each week, the caution usually needs speed to stay below roughly {percent(s["speed_noticed"])} for a month. A milder slowdown can pass unnoticed.</li>
<li>Deals created after {day(d["as_of"])} are not in the forecast.</li>
<li>Late or batched CRM updates look like a slowdown. Check that before acting.</li>
{"".join(f"<li>{x}</li>" for x in remarks)}</ul></section>
</main>
<footer class="wrap">Normal was learned from {d["history_weeks"]} weeks of history. The method was tested on simulated businesses and three public datasets, not on real B2B sales.</footer>
</body></html>
"""
