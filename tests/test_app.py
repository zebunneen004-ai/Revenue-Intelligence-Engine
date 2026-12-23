"""Hold the app to a second calculation of every number, written separately in Python with exact fractions."""
import csv
from collections import Counter, defaultdict
from datetime import date, datetime
from fractions import Fraction
import json
from pathlib import Path
import re
import shutil
import statistics
import subprocess

import pytest

from revenue_engine import app

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/revenue_engine/web"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
CENT = Fraction(1, 100)


@pytest.fixture(scope="module")
def built():
    return app.demo()


@pytest.fixture(scope="module")
def shown(built):
    """Every view the filters can reach, as the page calculates it."""
    files, forecast = built
    code = f"""
      const C=require({json.dumps(str(WEB / 'csv_review.js'))}); globalThis.CsvReview=C;
      const K=require({json.dumps(str(WEB / 'app/core.js'))}); const I=JSON.parse(require('fs').readFileSync(0,'utf8'));
      const tables=I.files.map(f=>C.parse(f.text)), maps=tables.map(t=>C.guess(t.headers));
      const r=K.open({{tables,maps,extras:tables.map((t,i)=>K.guessExtra(t.headers,maps[i])),dates:I.files.map(f=>f.date),currency:'AED',status:{{}},order:'dmy',scale:'',forecast:I.forecast}});
      if(r.errors.length) throw new Error(r.errors.join());
      const M=r.model, out=[];
      for(const market of ['',...M.markets]) for(const owner of ['',...M.owners]) {{
        const f={{}}; if(market) f.market=market; if(owner) f.owner=owner; const v=K.view(M,f), a=K.agreement(M,f);
        out.push({{market,owner,open:v.open,weighted:v.weighted,count:v.count,check:K.toCheck(M,f).map(x=>({{id:x.id,keys:x.reasons.map(r=>r.key),serious:x.reasons.some(r=>r.serious)}})),
          quality:Object.fromEntries(K.quality(M,f).map(c=>[c.key,c.ids])), state:K.forecastFor(M,f).state, agree:a&&a.same, headline:K.headline(M,f)}});
      }}
      console.log(JSON.stringify(out,(k,v)=>typeof v==='bigint'?String(v):v));"""
    done = subprocess.run([NODE, "-e", code], input=json.dumps({"files": files, "forecast": forecast}, default=float), capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def read(text):
    deals, repeats = {}, []
    for row in csv.DictReader(text.splitlines()):
        if not row["Opportunity Name"]:
            continue
        if row["Opportunity ID"] in deals:
            repeats.append(row["Opportunity ID"])
        stage = row["Stage"]
        deals[row["Opportunity ID"]] = dict(
            name=row["Opportunity Name"], owner=row["Opportunity Owner"] or "No owner", market=row["Billing Country"], stage=stage,
            status={"Closed Won": "won", "Closed Lost": "lost"}.get(stage, "open"), days=int(row["Stage Duration"]),
            amount=Fraction(row["Amount"].replace(",", "")), chance=Fraction(row["Probability (%)"].rstrip("%")) / 100,
            category=row["Forecast Category"], close=datetime.strptime(row["Close Date"], "%d/%m/%Y").date(), step=row["Next Step"],
            touched=datetime.strptime(row["Last Activity"], "%d/%m/%Y").date() if row["Last Activity"] else None)
    return deals, repeats


def expected(before, after, inside):
    live = lambda d: d is not None and d["status"] == "open" and inside(d)
    opened, weighted, items = defaultdict(Fraction), defaultdict(Fraction), defaultdict(set)
    for oid in {*before, *after}:
        a, b = before.get(oid), after.get(oid)
        if live(a) and live(b):
            opened["size"] += b["amount"] - a["amount"]
            weighted["size"] += (b["amount"] - a["amount"]) * (a["chance"] + b["chance"]) / 2
            weighted["odds"] += (b["chance"] - a["chance"]) * (a["amount"] + b["amount"]) / 2
        elif live(a):
            why = "missing" if b is None else "out" if b["status"] == "open" else b["status"]
            opened[why] -= a["amount"]
            weighted[why] -= a["amount"] * a["chance"]
            items[why].add(oid)
        elif live(b):
            why = "first" if a is None else "in" if a["status"] == "open" else "reopen"
            opened[why] += b["amount"]
            weighted[why] += b["amount"] * b["chance"]
            items[why].add(oid)
    return opened, weighted, items


def flags(before, after, usual, today):
    """Why each open deal is worth a look."""
    out = {}
    for oid, b in after.items():
        if b["status"] != "open":
            continue
        a, left, why = before.get(oid), (b["close"] - today).days, set()
        counted_on = b["category"] in ("Commit", "Best Case")
        if left < 0: why.add("late")
        if not b["step"] and (counted_on or 0 <= left <= 30): why.add("nostep")
        if 0 <= left <= 14 and b["chance"] < Fraction(1, 2): why.add("soon")
        if a and a["status"] == "open":
            if b["close"] > a["close"]: why.add("pushed")
            if a["amount"] - b["amount"] >= a["amount"] / 10 and a["amount"] > b["amount"]: why.add("cut")
            if a["chance"] - b["chance"] >= Fraction(1, 10): why.add("odds")
        if b["days"] >= 60 and b["days"] >= 2 * usual[b["stage"]]: why.add("stuck")
        if b["touched"] and (today - b["touched"]).days >= 30: why.add("quiet")
        if why:
            out[oid] = (why, "late" in why or (not b["step"] and counted_on))
    return out


@needs_node
def test_every_filter_shows_numbers_that_a_second_calculation_agrees_with(built, shown):
    (before, _), (after, repeats) = (read(f["text"]) for f in built[0])
    today = date.fromisoformat(app.DATES[1])
    usual = {s: statistics.median_low([d["days"] for d in after.values() if d["stage"] == s and d["status"] == "open"]) for s in app.DEMO_STAGES.split(",")}
    flagged = flags(before, after, usual, today)
    assert len(shown) == 7 * 20  # six markets and nineteen owners, each with "all"
    for v in shown:
        inside = lambda d: v["market"] in ("", d["market"]) and v["owner"] in ("", d["owner"])
        opened, weighted, items = expected(before, after, inside)
        total = lambda side, f: sum((f(d) for d in side.values() if d["status"] == "open" and inside(d)), Fraction(0))
        assert Fraction(int(v["open"]["start"]), 100) == total(before, lambda d: d["amount"])
        assert Fraction(int(v["open"]["end"]), 100) == total(after, lambda d: d["amount"])
        for c in v["open"]["causes"]:
            assert Fraction(int(c["amount"]), 100) == opened[c["key"]]
            assert sum(int(x["amount"]) for x in c["items"]) == int(c["amount"])
            assert c["key"] == "size" or {x["id"] for x in c["items"]} == items[c["key"]]
        assert sum(int(c["amount"]) for c in v["open"]["causes"]) == int(v["open"]["change"])
        w = v["weighted"]
        for side, key in ((before, "start"), (after, "end")):
            assert abs(Fraction(int(w[key]), 100) - total(side, lambda d: d["amount"] * d["chance"])) <= CENT / 2
        names = {"rate": "odds"}
        shown_causes = {names.get(c["key"], c["key"]): Fraction(int(c["amount"]), 100) for c in w["causes"]}
        for key in {*shown_causes, *weighted}:
            assert abs(shown_causes.get(key, 0) - weighted[key]) <= CENT / 2, (v["market"], v["owner"], key)
        assert sum(int(c["amount"]) for c in w["causes"]) + int(w["rounding"]) == int(w["change"])
        here = {i: d for i, d in after.items() if d["status"] == "open" and inside(d)}
        assert v["count"]["end"] == len(here)
        assert {x["id"]: (set(x["keys"]), x["serious"]) for x in v["check"]} == {i: f for i, f in flagged.items() if i in here}
        urgent = [x["serious"] for x in v["check"]]
        assert urgent == sorted(urgent, reverse=True)
        q = v["quality"]
        assert set(q["late"]) == {i for i, d in here.items() if d["close"] < today}
        assert set(q["next"]) == {i for i, d in here.items() if not d["step"]}
        assert set(q["owner"]) == {i for i, d in here.items() if d["owner"] == "No owner"}
        assert set(q["repeat"]) == {i for i in repeats if i in here}


@needs_node
def test_the_forecast_and_the_exports_describe_the_same_deals(built, shown):
    files, forecast = built
    after, _ = read(files[1]["text"])
    for name, data in [("", forecast["all"]), *forecast["markets"].items()]:
        here = [d for d in after.values() if d["status"] == "open" and name in ("", d["market"])]
        assert (data["open_deals"], data["open_value"]) == (len(here), sum(d["amount"] for d in here))
    views = {(v["market"], v["owner"]): v for v in shown}
    assert all(views[m, ""]["agree"] for m in ("", *forecast["markets"]))
    states = {m: views[m, ""]["state"] for m in ("", *forecast["markets"])}
    assert Counter(states.values()) == {"caution": 2, "ready": 1, "withheld": 4}
    assert states["Saudi Arabia"] == states[""] == "caution"  # the only market whose deals were slowed
    assert all(v["state"] == "owner" for k, v in views.items() if k[1])


@needs_node
def test_the_opening_sentence_never_contradicts_the_numbers(shown):
    for v in shown:
        title = v["headline"]["title"]
        change, w = int(v["open"]["change"]), int(v["weighted"]["change"])
        if re.match(r"Open pipeline rose", title):
            assert change > 0
        if re.match(r"Open pipeline fell", title):
            assert change < 0
        if "weighted value fell" in title:
            assert w < 0
        if "weighted value rose" in title:
            assert w > 0


def test_published_demo_is_the_current_build(built):
    assert (ROOT / "docs/index.html").read_text(encoding="utf-8") == app.page(*built, simulated=True), "Run: revenue-app --demo --output docs/index.html"


def test_the_page_can_reach_nothing_and_never_writes_html_from_data(built):
    html = app.page(*built, simulated=True)
    assert "default-src 'none'" in html and "connect-src" not in html
    assert not re.search(r"<(script|link|img|iframe)[^>]+(src|href)=", html)
    for name in ("csv_review.js", "app/core.js", "app/ui.js"):
        code = (WEB / name).read_text(encoding="utf-8")
        assert not re.search(r"innerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function|fetch\(|XMLHttpRequest|sendBeacon|WebSocket", code), name


def test_text_in_a_file_cannot_become_code():
    files = [{"name": "</script><script>alert(1)</script>", "date": "2026-01-01", "text": "__CODE__ <!--<script>"}] * 2
    html = app.page(files)
    data = re.search(r'id="data">(.*?)</script>', html, re.S)[1]
    assert json.loads(data)["files"] == files and "<" not in data


def test_command_builds_from_own_files_and_explains_bad_input(tmp_path, capsys):
    a, b = (WEB / f"demo/pipeline-{d}.csv" for d in app.DATES)
    out = tmp_path / "app.html"
    base = ["--previous", str(a), "--current", str(b), "--output", str(out)]
    app.main([*base, "--dates", *app.DATES])
    data = json.loads(re.search(r'id="data">(.*?)</script>', out.read_text(encoding="utf-8"), re.S)[1])
    assert data["forecast"] is None and data["simulated"] is False
    app.main([*base, "--dates", *app.DATES, "--history", str(WEB / "demo/stage-history.csv.gz"), "--stages", app.DEMO_STAGES])
    data = json.loads(re.search(r'id="data">(.*?)</script>', out.read_text(encoding="utf-8"), re.S)[1])
    assert data["forecast"]["currency"] == "AED" and len(data["forecast"]["markets"]) == 6
    for extra, message in ((["--dates", *reversed(app.DATES)], "earlier than"), ([], "--dates"),
                           (["--dates", *app.DATES, "--history", str(a)], "--stages")):
        with pytest.raises(SystemExit):
            app.main([*base, *extra])
        assert message in capsys.readouterr().err
    book = tmp_path / "x.csv"
    book.write_bytes(b"PK\x03\x04")
    with pytest.raises(SystemExit):
        app.main(["--previous", str(book), "--current", str(b), "--dates", *app.DATES, "--output", str(out)])
    assert "Excel workbook" in capsys.readouterr().err
