"""Hold the app to a second calculation of every number, written separately in Python with exact fractions."""
import csv
from collections import Counter, defaultdict
from datetime import date, datetime
from fractions import Fraction
import json
from pathlib import Path
import random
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
          urgency:K.urgency(M,f), due:K.due(M,f,'2027-02-16'), quality:Object.fromEntries(K.quality(M,f).map(c=>[c.key,c.ids])), state:K.forecastFor(M,f).state, agree:a&&a.same, headline:K.headline(M,f)}});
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
            if a["amount"] != b["amount"] and a["chance"] + b["chance"]:
                items["size"].add(oid)
            if a["chance"] != b["chance"] and a["amount"] + b["amount"]:
                items["odds"].add(oid)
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
        # Which urgent deals were already urgent a week earlier, by the same rule applied to the earlier file.
        first_day = date.fromisoformat(app.DATES[0])
        pressing = lambda d, day: d["status"] == "open" and (d["close"] < day or (not d["step"] and d["category"] in ("Commit", "Best Case")))
        then = {i for i, d in before.items() if inside(d) and pressing(d, first_day)}
        now = {i for i, d in here.items() if pressing(d, today)}
        fresh = {i for i in now if i not in before or not pressing(before[i], first_day)}
        assert set(v["urgency"]["fresh"]) == fresh and v["urgency"]["now"] == len(now) and v["urgency"]["repeated"] == len(now - fresh)
        assert v["urgency"]["settled"] == sum(1 for i in then - now if i in here)
        assert v["urgency"]["closed"] == sum(1 for i in then if i in after and after[i]["status"] != "open")
        soon = [d for d in here.values() if d["close"] <= date(2027, 2, 16)]
        assert v["due"]["count"] == len(soon) and abs(Fraction(int(v["due"]["weighted"]), 100) - sum((d["amount"] * d["chance"] for d in soon), Fraction(0))) <= CENT / 2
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


MINUS = "\u2212"
CAUSE_WORDS = {"first": "new deals", "reopen": "reopened deals", "in": "deals moved in", "size": "changes in deal size", "odds": "changes in CRM probability",
               "won": "deals won", "lost": "deals lost", "out": "deals moved out", "missing": "deals no longer in the export"}


def half_up(x):
    return (1 if x >= 0 else -1) * int(abs(x) + Fraction(1, 2))


def in_words(cents):
    """An amount as the app writes it: 1.49M, 465k, 12."""
    for least, unit, places, mark in ((99_950_000_000, 100_000_000_000, 2, "bn"), (99_950_000, 100_000_000, 2, "M"), (100_000, 100_000, 0, "k"), (0, 100, 0, "")):
        if abs(cents) >= least:
            whole, part = divmod(half_up(Fraction(abs(cents) * 10**places, unit)), 10**places)
            return f"AED\u00a0{whole:,}" + (f".{part:0{places}}" if places else "") + mark


def expected_why(before, after, inside):
    """The sentences that explain the weighted change, from exact fractions. None when the total is withheld."""
    ends = [[d for d in side.values() if d["status"] == "open" and inside(d)] for side in (before, after)]
    if any(d["chance"] is None for side in ends for d in side):
        return None
    start, end = (half_up(sum((d["amount"] * d["chance"] for d in side), Fraction(0)) * 100) for side in ends)
    change = end - start
    _, weighted, items = expected(before, after, inside)
    cents = {k: half_up(x * 100) for k, x in weighted.items()}
    same_way = {k: abs(x) for k, x in cents.items() if x * change > 0}
    if not same_way:
        return []
    most = max(same_way.values())
    leaders = [k for k in CAUSE_WORDS if same_way.get(k) == most]
    lead = next((k for k in leaders if k != "won"), "won")
    deals = lambda k: f"{len(items[k])} deal" + ("" if len(items[k]) == 1 else "s")
    won = same_way.get("won", 0)

    def named(k):
        """The deal behind a cause, when one deal is at least half of it. Size and probability changes can pull both ways."""
        if k in ("size", "odds"):
            return ""
        side = after if k in ("first", "in", "reopen") else before
        worth = {str(i): half_up(side[i]["amount"] * side[i]["chance"] * 100) for i in items[k]}
        top = min(worth, key=lambda i: (-worth[i], i))
        name = next(side[i].get("name") or i for i in items[k] if str(i) == top)
        if len(worth) == 1:
            return f" It was “{name}”."
        return f" One deal, “{name}”, was {in_words(worth[top])} of that." if 2 * worth[top] >= abs(cents[k]) else ""

    if lead == "won" and 2 * won >= abs(change):
        part = "more than the whole fall" if won > abs(change) else "the whole fall" if won == abs(change) else "more than half of the fall"
        return [f"Winning {deals('won')} took {in_words(won)} out of the pipeline. That is {part}." + named("won")]
    out = [f"The largest cause was {CAUSE_WORDS[lead]}: {'+' if change > 0 else MINUS}{in_words(most)} across {deals(lead)}." + named(lead)]
    if won and 2 * won >= abs(change):
        out.append(f"Winning {deals('won')} took out another {in_words(won)}.")
    return out


@needs_node
def test_the_opening_sentence_names_the_largest_cause_in_every_view(built, shown):
    (before, _), (after, _) = (read(f["text"]) for f in built[0])
    for v in shown:
        why = expected_why(before, after, lambda d: v["market"] in ("", d["market"]) and v["owner"] in ("", d["owner"]))
        said = [s for s in v["headline"]["why"] if "of normal speed" not in s]
        assert said == why, (v["market"], v["owner"])
    default = next(v for v in shown if not v["market"] and not v["owner"])
    assert default["headline"]["why"][0].startswith("The largest cause was deals lost")  # it once credited the wins


def opening(pairs, owners=("",)):
    """What the app says about pairs of exports. A deal is (owner, stage, amount, probability), as text."""
    def export(deals):
        rows = [f'{i},{owner},{stage},{amount},{chance},30/12/2026' for i, (owner, stage, amount, chance) in deals.items()]
        return "\n".join(["Deal ID,Owner,Stage,Amount,Probability,Close Date", "anchor,Zed,Demo,0,2%,30/12/2026", *rows])
    code = f"""
      const C=require({json.dumps(str(WEB / 'csv_review.js'))}); globalThis.CsvReview=C;
      const K=require({json.dumps(str(WEB / 'app/core.js'))}); const I=JSON.parse(require('fs').readFileSync(0,'utf8'));
      console.log(JSON.stringify(I.pairs.map(p=>{{
        const tables=p.map(C.parse), maps=tables.map(t=>C.guess(t.headers));
        const r=K.open({{tables,maps,extras:[{{}},{{}}],dates:['2026-12-11','2026-12-18'],currency:'AED',status:{{}},order:'dmy',scale:'percent',forecast:null}});
        if(r.errors.length) throw new Error(r.errors.join());
        return I.owners.map(owner=>{{
          const f=owner?{{owner}}:{{}}, full=K.headline(r.model,f), first=K.story(r.model,f);
          if(first.lead ? !full.why[0].startsWith(first.lead) : full.why.some(s=>s!==first.warning)) throw new Error('The first screen says something else');
          return full;
        }});
      }})));"""
    done = subprocess.run([NODE, "-e", code], input=json.dumps({"pairs": [[export(a), export(b)] for a, b in pairs], "owners": owners}), capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def deal(stage, amount, chance="50%", owner="Ana"):
    return owner, stage, str(amount), chance


@needs_node
@pytest.mark.parametrize("before, after, why", [
    pytest.param({1: deal("Demo", 200_000)}, {1: deal("Closed Won", 200_000)},
                 ["Winning 1 deal took AED 100k out of the pipeline. That is the whole fall. It was “1”."], id="only a win"),
    pytest.param({1: deal("Demo", 200_000), 2: deal("Demo", 100_000)}, {1: deal("Closed Won", 200_000), 2: deal("Closed Lost", 100_000)},
                 ["Winning 1 deal took AED 100k out of the pipeline. That is more than half of the fall. It was “1”."], id="win larger than loss"),
    pytest.param({1: deal("Demo", 100_000), 2: deal("Demo", 2_000_000)}, {1: deal("Closed Won", 100_000), 2: deal("Closed Lost", 2_000_000), 3: deal("Demo", 1_900_000)},
                 ["The largest cause was deals lost: \u2212AED 1.00M across 1 deal. It was “2”.", "Winning 1 deal took out another AED 50k."], id="new deals hide a larger loss"),
    pytest.param({1: deal("Demo", 100_000), 2: deal("Demo", 100_000)}, {1: deal("Closed Won", 100_000), 2: deal("Closed Lost", 100_000)},
                 ["The largest cause was deals lost: \u2212AED 50k across 1 deal. It was “2”.", "Winning 1 deal took out another AED 50k."], id="a win never leads a tie"),
    pytest.param({1: deal("Demo", 20_000), 2: deal("Demo", 100_000)}, {1: deal("Closed Won", 20_000), 2: deal("Closed Lost", 100_000)},
                 ["The largest cause was deals lost: \u2212AED 50k across 1 deal. It was “2”."], id="a small win is left to the chart"),
    pytest.param({1: deal("Demo", 100_000), 2: deal("Demo", 200_000, "80%")}, {1: deal("Closed Won", 100_000), 2: deal("Demo", 200_000, "50%")},
                 ["The largest cause was changes in CRM probability: \u2212AED 60k across 1 deal."], id="probability cut"),
    pytest.param({1: deal("Demo", 100_000), 2: deal("Demo", 120_000)}, {1: deal("Closed Won", 100_000), 3: deal("Demo", 40_000)},
                 ["The largest cause was deals no longer in the export: \u2212AED 60k across 1 deal. It was “2”.", "Winning 1 deal took out another AED 50k."], id="missing deal"),
    pytest.param({1: deal("Closed Lost", 80_000), 2: deal("Demo", 20_000)}, {1: deal("Demo", 80_000), 2: deal("Closed Won", 20_000)},
                 ["The largest cause was reopened deals: +AED 40k across 1 deal. It was “1”."], id="a rise"),
    pytest.param({1: deal("Demo", 100_000), 2: deal("Demo", 60_000), 3: deal("Demo", 40_000)}, {i: deal("Closed Lost", 1) for i in (1, 2, 3)},
                 ["The largest cause was deals lost: \u2212AED 100k across 3 deals. One deal, “1”, was AED 50k of that."], id="exactly half is named"),
    pytest.param({1: deal("Demo", 99_000), 2: deal("Demo", 61_000), 3: deal("Demo", 40_000)}, {i: deal("Closed Lost", 1) for i in (1, 2, 3)},
                 ["The largest cause was deals lost: \u2212AED 100k across 3 deals."], id="less than half is not"),
    pytest.param({1: deal("Demo", 100_000)}, {1: deal("Demo", 100_000)}, [], id="no change"),
    pytest.param({1: deal("Demo", 100_000)}, {1: deal("Closed Won", 100_000), 2: deal("Demo", 5, "")}, [], id="weighted value withheld"),
    pytest.param({}, {}, [], id="no deals"),
])
def test_the_opening_sentence_case_by_case(before, after, why):
    [[said]] = opening([(before, after)])
    assert [s.replace("\u00a0", " ") for s in said["why"]] == why


@needs_node
def test_an_owner_with_no_deals_gets_no_explanation():
    [[said]] = opening([({}, {})], ["Nobody"])
    assert said == {"title": "No open deals here", "why": []}


@needs_node
def test_random_portfolios_never_credit_a_smaller_cause():
    rng = random.Random(11)

    def one(stages=("Demo",) * 8 + ("Closed Won", "Closed Lost")):
        odd = ["0.01", "0.5", "120000.75", "9999999999999.99"]  # up to the largest amount the importer reads
        amount = rng.choice(odd) if rng.random() < .04 else rng.choice(["50000", "80000", str(rng.randint(1, 300_000))])
        return [rng.choice(["Ana", "Ben"]), rng.choice(stages), amount, f"{rng.choice([0, 10, 25, 50, 50, 80, 33.333333])}%"]

    def later(d):
        d, fresh = list(d), one()
        if rng.random() < .15: d[0] = fresh[0]
        if rng.random() < .6: d[1] = rng.choice(["Demo", "Closed Won", "Closed Lost"])
        if rng.random() < .3: d[2] = fresh[2]
        if rng.random() < .3: d[3] = fresh[3]
        return d

    pairs = []
    for _ in range(600):
        a = {i: one() for i in range(rng.randint(0, 10))}
        b = {i: later(d) for i, d in a.items() if rng.random() < .9} | {i: one() for i in range(10, 10 + rng.randint(0, 3))}
        if b and rng.random() < .05:
            rng.choice(list(b.values()))[3] = ""
        pairs.append((a, b))

    exact = lambda side: {i: dict(owner=o, status={"Closed Won": "won", "Closed Lost": "lost"}.get(s, "open"), amount=Fraction(m), chance=Fraction(c.rstrip("%")) / 100 if c else None)
                          for i, (o, s, m, c) in side.items()}
    leads = Counter()
    for (a, b), views in zip(pairs, opening(pairs, ["", "Ana", "Ben"]), strict=True):
        for owner, said in zip(("", "Ana", "Ben"), views, strict=True):
            why = expected_why(exact(a), exact(b), lambda d: owner in ("", d["owner"]))
            assert said["why"] == (why or []), (owner, a, b)
            leads["withheld" if why is None else "silent" if not why else "win second" if len(why) == 2 else "win" if why[0].startswith("Winning") else why[0].split(":")[0]] += 1
    causes = {f"The largest cause was {w}" for k, w in CAUSE_WORDS.items() if k != "won"}
    assert causes | {"win", "win second", "withheld", "silent"} <= {k for k, n in leads.items() if n >= 5}, leads  # every branch was really tried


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


def looked_at(files, forecast, body, currency="AED"):
    """Run a line of JavaScript on the opened exports. `M` is the model, and `K` the app's calculations."""
    code = f"""
      const C=require({json.dumps(str(WEB / 'csv_review.js'))}); globalThis.CsvReview=C;
      const K=require({json.dumps(str(WEB / 'app/core.js'))}); const I=JSON.parse(require('fs').readFileSync(0,'utf8'));
      const tables=I.files.map(C.parse), maps=tables.map(t=>C.guess(t.headers));
      const r=K.open({{tables,maps,extras:tables.map((t,i)=>K.guessExtra(t.headers,maps[i])),dates:['2026-12-11','2026-12-18'],currency:'{currency}',status:{{}},order:'dmy',scale:'percent',forecast:I.forecast}});
      if(r.errors.length) throw new Error(r.errors.join());
      const M=r.model; console.log(JSON.stringify({body},(k,v)=>typeof v==='bigint'?String(v):v));"""
    done = subprocess.run([NODE, "-e", code], input=json.dumps({"files": files, "forecast": forecast}), capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


MATCH = "(({onlyExport,onlyHistory,stage,amount,same,share})=>({only:[onlyExport.length,onlyHistory.length],stage,amount,same,share}))(K.agreement(M))"


@needs_node
def test_equal_totals_from_different_deals_never_pass(built):
    """The count and the value once decided this. Two exports with no deal in common could then be called the same."""
    files, forecast = built
    texts = [f["text"] for f in files]
    look = lambda change: looked_at([change(t) for t in texts], forecast, "{m:%s,all:K.forecastFor(M).state,qatar:K.forecastFor(M,{market:'Qatar'}).data.withheld,h:K.headline(M)}" % MATCH)
    fine = look(lambda t: t)
    assert fine["m"] == {"only": [0, 0], "stage": [], "amount": [], "same": True, "share": 0} and fine["all"] == "caution"
    other = look(lambda t: t.replace("OPP", "OTHER"))
    assert other["m"]["only"] == [551, 551] and not other["m"]["same"]
    assert other["all"] == "withheld" and other["qatar"] == "different" and "normal speed" not in " ".join(other["h"]["why"])
    # Two deals that swap IDs leave every total alone.
    a, b = ("OPP000961", "OPP002803")
    swap = look(lambda t: t.replace(a, "#").replace(b, a).replace("#", b))
    assert set(swap["m"]["amount"]) == {a, b} and not swap["m"]["same"] and swap["all"] == "caution"
    cheap = look(lambda t: re.sub(r'"[\d,]+\.00"', "100", t))
    assert len(cheap["m"]["amount"]) == 551 and cheap["all"] == "withheld"


@needs_node
def test_a_stage_or_an_id_written_another_way_still_matches():
    short, long = "006A0000001bCdE", "006A0000001bCdEIAU"
    head = "Deal ID,Stage,Amount,Close Date\n"
    check = lambda mine, theirs, stage, held: looked_at([head + f"{mine},{stage},5,30/12/2026"] * 2, {
        "all": {"withheld": "history", "reason": ""}, "markets": {}, "open": {"newest": "2026-12-18", "stages": {"proposal": "Proposal", "price quote": "Proposal"},
                                                                             "deals": {theirs: [held, 500, None]}}}, MATCH)
    full = looked_at([head + f"{short},Demo,5,30/12/2026"] * 2, None, f"C.longId('{short}')")
    assert len(full) == 18 and long[:15] == full[:15]
    for mine, theirs in ((short, full), (full, short), (short, short)):
        assert check(mine, theirs, "Price-Quote", "Proposal")["same"]
    assert check(short, full, "Proposal", "Demo")["stage"] == [short]


BLANK = "Deal ID,Stage,Amount,Probability,Close Date\n"


@needs_node
def test_an_amount_that_goes_blank_is_not_a_cut():
    before = BLANK + "1,Demo,100000,50%,30/12/2026\n2,Demo,1000,50%,30/12/2026\n3,Demo,,50%,30/12/2026\n4,Demo,0,50%,30/12/2026"
    after = BLANK + "1,Demo,,50%,30/12/2026\n2,Demo,3000,50%,30/12/2026\n3,Demo,40000,50%,30/12/2026\n4,Demo,0,50%,30/12/2026"
    seen = looked_at([before, after], None, """{v:K.view(M), keys:K.reasons(M,'1').map(r=>r.key), h:K.headline(M), alerts:M.alerts,
        known:[K.known(K.view(M).open),K.known(K.view(M).weighted)], q:Object.fromEntries(K.quality(M).map(c=>[c.key,c.ids])), csv:K.csv(M,['1','4'])}""")
    causes = {c["key"]: int(c["amount"]) for c in seen["v"]["open"]["causes"]}
    assert causes == {"blank": -6_000_000, "size": 200_000} and sum(causes.values()) == int(seen["v"]["open"]["change"])
    assert {c["key"]: int(c["amount"]) for c in seen["v"]["weighted"]["causes"]} == {"blank": -3_000_000, "size": 100_000}
    assert seen["known"] == ["200000", "100000"] and seen["keys"] == ["blank"]
    assert seen["h"]["title"].replace("\u00a0", " ") == "Where amounts are known, open pipeline rose AED 2k and its weighted value rose AED 1k"
    said = " ".join(seen["alerts"]).replace("\u00a0", " ")
    assert "1 open deal worth AED 100,000 on 11 December has no amount in the later export" in said
    assert "1 open deal had no amount before and is now worth AED 40,000" in said
    assert seen["q"]["amount"] == ["1"] and seen["q"]["zero"] == ["4"]
    rows = list(csv.DictReader(seen["csv"].lstrip("\ufeff").splitlines()))
    assert [r["Amount"] for r in rows] == ["", "0.00"]


@needs_node
def test_a_saved_page_leaves_out_what_the_app_does_not_read(tmp_path, capsys):
    fields, needed = app.page_columns()
    lists = looked_at([BLANK + "1,Demo,5,50%,30/12/2026"] * 2, None, "[...C.FIELDS,...K.EXTRA].map(f=>[f.key,f.names,!!f.required])")
    assert {k: sorted(v) for k, v in fields.items() if k != "lane"} == {k: sorted(n) for k, n, _ in lists}
    assert needed == {k for k, _, must in lists if must} == {"id", "amount", "stage", "close"}
    text = 'Pipeline report\n\nDeal ID,Stage,Amount,Close Date,Phone,Pipeline,Notes\n1,Demo,"1,000",30/12/2026,555-0101,New,"say ""no"", then\nwait"\nTotal,,"1,000",,,,\n'
    path = tmp_path / "x.csv"
    path.write_text(text, encoding="utf-8")
    out = tmp_path / "app.html"
    base = ["--previous", str(path), "--current", str(path), "--dates", *app.DATES, "--output", str(out)]
    app.main(base)
    page, told = out.read_text(encoding="utf-8"), capsys.readouterr().out
    assert "555-0101" not in page and "then" not in json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1])["files"][0]["text"]
    assert "Phone, Notes" in told and "Pipeline" not in told
    kept, _ = app.without_unused(text)
    assert looked_at([kept] * 2, None, "K.view(M).open.end") == "100000"
    app.main([*base, "--keep", "Phone"])
    assert "555-0101" in out.read_text(encoding="utf-8")
    odd = text.replace("Amount", "Prix")
    assert app.without_unused(odd) == (odd, [])  # the user must still choose the column in the page


@needs_node
@pytest.mark.parametrize("before, after, heading, read", [
    ("50", "0.5", "Probability (%)", ["percent", None]), ("0.5", "50", "Probability (%)", [None, "percent"]), ("0.5", "0.5", "Probability", ["fraction", "fraction"]),
    ("50", "0", "Probability (%)", ["percent", "percent"]), ("50", "1", "Probability (%)", ["percent", "percent"]), ("0.5", "0.5", "Probability (%)", [None, None]),
])
def test_two_files_on_different_probability_scales_are_asked_about(before, after, heading, read):
    """A fraction under a percent heading, beside a file in percent, was read as half of one percent."""
    text = f"Deal ID,Stage,Amount,{heading},Close Date\n1,Demo,5,#,30/12/2026"
    code = f"""const C=require({json.dumps(str(WEB / 'csv_review.js'))}); const t=JSON.parse(process.argv[1]).map(C.parse);
      console.log(JSON.stringify(C.scales(t,t.map(x=>C.guess(x.headers)),'')));"""
    done = subprocess.run([NODE, "-e", code, json.dumps([text.replace("#", before), text.replace("#", after)])], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == read
