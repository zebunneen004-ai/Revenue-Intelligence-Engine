"""Run the browser engine in Node and hold it to the Python implementation."""
import json
from pathlib import Path
import random
import re
import shutil
import subprocess

import pytest

from revenue_engine.browser_review import page, samples
from revenue_engine.pipeline_review import demo
from revenue_engine.review_html import render
from revenue_engine.weighted_bridge import ALL, scopes, summarize

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "src/revenue_engine/web/csv_review.js"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
HEAD = "Id,Amount,Stage,Close Date,Owner,Probability,Country,Forecast Category,Next Step\n"
ROW = "D1,1000,Proposal,2026-12-28,Ana,50,Oman,Commit,Call\n"


def node(body, value):
    code = f"const C=require({json.dumps(str(ENGINE))});const I=JSON.parse(require('fs').readFileSync(0,'utf8'));" \
           f"const out=(()=>{{{body}}})();console.log(JSON.stringify(out));"
    done = subprocess.run([NODE, "-e", code], input=json.dumps(value), capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def review(before, after, **options):
    return node("""
      let tables; try{tables=I.files.map(C.parse);}catch(e){return {errors:[e.message],notes:[],data:null};}
      const maps=tables.map(t=>C.guess(t.headers));
      return C.review(tables,{maps,dates:["2026-12-07","2026-12-14"],currency:"AED",status:{},order:"dmy",...I.options});
    """, {"files": [before, after], "options": options})


def published(report):
    return json.loads(re.search(r'id="data">(.*?)</script>', render(report), re.S)[1])


@needs_node
def test_sample_exports_reproduce_the_python_report_exactly():
    result = review(*(f["text"] for f in samples()))
    expected = published(demo())
    assert result["errors"] == []
    assert result["data"]["records"] == expected["records"]
    assert result["data"]["views"] == expected["views"]
    assert sum("footer line" in n for n in result["notes"]) == 2


@needs_node
def test_random_portfolios_match_python_to_the_last_unit():
    rng = random.Random(7)
    portfolios = []
    for _ in range(60):
        sides = [{}, {}]
        for i in range(rng.randint(3, 40)):
            for side in sides:
                if rng.random() < 0.85:
                    side[f"D{i:03}"] = dict(
                        market=rng.choice(["Oman", "Qatar", "UAE"]), owner=rng.choice("AB"),
                        status=rng.choice(["open"] * 6 + ["won", "lost"]), amount=rng.randint(0, 10**9),
                        rate=None if rng.random() < 0.01 else rng.randint(0, 100_000_000), close="2026-12-28",
                        category="Commit", due_without_step=False, next=True, high=rng.random() < 0.2)
        portfolios.append(sides)
    got = node("""return I.map(sides=>{const m=sides.map(s=>new Map(Object.entries(s).map(([k,d])=>[k,{...d,amount:BigInt(d.amount)}])));
      return C.build(m[0],m[1],{previous:"a",current:"b",currency:"AED",notes:[]});});""", portfolios)
    withheld = 0
    for (old, new), data in zip(portfolios, got):
        records, groups = {}, {ALL: []}
        for oid in sorted(old.keys() | new.keys()):
            pair = [old.get(oid), new.get(oid)]
            keys = scopes(pair[0]) | scopes(pair[1])
            if keys:
                records[oid] = pair
                for k in keys:
                    groups.setdefault(k, []).append(oid)
        views = [summarize(records, k, groups[k]) for k in [ALL, *sorted(set(groups) - {ALL})]]
        report = dict(version=1, currency="AED", previous="a", current="b", records=records, views=views)
        assert data["views"] == published(report)["views"]
        withheld += views[0]["drivers"] is None
    assert 0 < withheld < 60


@needs_node
@pytest.mark.parametrize("before, after, options, message", [
    (HEAD + ROW, HEAD + ROW.replace("1000", '"1.000,00"'), {}, "Cannot read the amount for D1"),
    (HEAD + ROW, HEAD + ROW.replace("1000", "-5"), {}, "Cannot read the amount for D1"),
    (HEAD + ROW, HEAD + ROW.replace(",50,", ",150,"), {}, "Cannot read the probability for D1"),
    (HEAD + ROW, HEAD + ROW.replace("2026-12-28", "31/02/2026"), {}, "Cannot read the close date for D1"),
    (HEAD + ROW, HEAD + ROW + ROW.replace("1000", "2000"), {}, "more than once with different details: D1"),
    (HEAD + ROW, HEAD + ROW.replace("D1", ""), {}, "no deal ID"),
    (HEAD + ROW, HEAD + ROW, {"dates": ["2026-12-14", "2026-12-07"]}, "later date"),
    (HEAD + ROW, HEAD + ROW, {"currency": "JPY"}, "supported currency"),
    (HEAD + ROW, HEAD.replace("Probability", "Other") + ROW, {}, "Probability is matched in only one file"),
    (HEAD + ROW, HEAD + ROW.replace("Call", '"Call'), {}, "never closed"),
    (HEAD + ROW, HEAD, {}, "No data rows"),
    (HEAD.replace("Country", "Id") + ROW, HEAD + ROW, {}, 'both called "Id"'),
    (HEAD.replace("Country", "Currency") + ROW.replace("Oman", "USD"),
     HEAD.replace("Country", "Currency") + ROW.replace("Oman", "USD"), {}, "file is in USD"),
    # The currency can also be written inside the amount.
    (HEAD + ROW, HEAD + ROW.replace("1000", "USD 1000"), {}, "file is in USD"),
    (HEAD + ROW, HEAD + ROW.replace("1000", "1000 €"), {}, "file is in EUR"),
    (HEAD + ROW, HEAD + ROW.replace("1000", "KWD 1000"), {}, "file is in KWD but the review is set to AED"),
    (HEAD + ROW, HEAD + ROW.replace("1000", "AED 1000") + ROW.replace("D1", "D2").replace("1000", "$1000"), {}, "mixes currencies (AED, USD)"),
    (HEAD.replace("Country", "Currency") + ROW.replace("Oman", "AED"),
     HEAD.replace("Country", "Currency") + ROW.replace("Oman", "AED").replace("1000", "USD 1000"), {}, "mixes currencies (AED, USD)"),
    # Every probability is 1. Is that 1% or 100%?
    (HEAD + ROW.replace(",50,", ",1,"), HEAD + ROW.replace(",50,", ",1.0,"), {}, "whether 1 means 1% or 100%"),
])
def test_unreadable_input_is_refused_with_a_reason(before, after, options, message):
    result = review(before, after, **options)
    assert result["data"] is None
    assert any(message in e for e in result["errors"]), result["errors"]


@needs_node
def test_assumptions_are_reported():
    blank = HEAD + "D1,,Proposal,2026-12-28,Ana,,Oman,Commit,Call\n" + ROW.replace("D1", "D2") * 2
    notes = " ".join(review(HEAD + ROW, blank)["notes"])
    assert "1 deal open with no amount, counted as zero: D1" in notes
    assert "1 deal open with no probability: D1" in notes
    assert "Ignored identical repeated rows for 1 deal: D2" in notes
    gone = " ".join(review(HEAD + ROW, HEAD + ROW.replace("D1", "D2"))["notes"])
    assert "More than half" in gone and "no won or lost deals" in gone


@needs_node
def test_fractions_and_separators_are_recognised():
    a = (HEAD + ROW).replace(",50,", ",0.5,").replace(",", ";")
    result = review(a, a.replace("0.5", "0.8"))
    assert result["data"]["views"][0]["end"]["weighted"] == "80000"
    assert any("0.8 is read as 80%" in n for n in result["notes"])


@needs_node
def test_a_probability_of_one_is_never_guessed():
    ones, half, whole = (HEAD + ROW.replace(",50,", f",{p},") for p in ("1", "0.5", "50"))
    weighted = lambda r: [r["data"]["views"][0][k]["weighted"] for k in ("start", "end")]
    assert weighted(review(ones, ones, scale="fraction")) == ["100000", "100000"]
    assert weighted(review(ones, ones, scale="percent")) == ["1000", "1000"]
    # The other week settles it.
    assert weighted(review(ones, half)) == ["100000", "50000"]
    assert weighted(review(ones, whole)) == ["1000", "50000"]
    assert weighted(review(ones.replace(",1,", ",1%,"), ones)) == ["1000", "1000"]
    nothing = HEAD + ROW.replace(",50,", ",0,")
    assert weighted(review(nothing, nothing)) == ["0", "0"]


@needs_node
def test_a_percent_heading_over_fractions_is_asked_about():
    """0.5 under "Probability (%)" is 0.5% or 50%. The wrong guess is wrong by 100 times."""
    def export(*chances, heading="Probability (%)"):
        rows = "".join(ROW.replace("D1", f"D{i}").replace("1000", "100").replace(",50,", f",{c},") for i, c in enumerate(chances))
        return HEAD.replace("Probability", heading) + rows
    end = lambda r: r["data"] and r["data"]["views"][0]["end"]["weighted"]
    for chances in (("0.5", "0.8"), ("0.5", "1"), (".5", "0")):
        for heading in ("Probability (%)", "Probability %"):
            unsure = review(export(*chances, heading=heading), export(*chances, heading=heading))
            assert unsure["data"] is None and any("whether 1 means 1% or 100%" in e for e in unsure["errors"])
    small = export("0.5", "0.8")
    assert end(review(small, small, scale="percent")) == "130"
    assert end(review(small, small, scale="fraction")) == "13000"
    # A % sign, or any value above 1, settles it without a question.
    assert end(review(export("0.5%", "0.8%"), export("0.5%", "0.8%"))) == "130"
    assert end(review(export("0.5", "80"), export("0.5", "80"))) == "8050"
    # Two files that point in different directions are never mixed. The first of these was once read as half of one percent.
    assert end(review(export("50", "80"), small)) is None
    assert end(review(export("50", "80"), small, scale="fraction")) == "13000"
    plain = {"heading": "Probability"}
    assert end(review(export("50", "80", **plain), export("0.5", "0.8", **plain))) is None
    assert end(review(export("0.5", "0.8", **plain), export("0.5", "0.8", **plain))) == "13000"
    assert end(review(export("0.5", "0.8", **plain), small)) is None
    assert end(review(export("0.5", "0.8", **plain), small, scale="percent")) == "130"


@needs_node
@pytest.mark.parametrize("status, names", [
    ("won", ["Closed Won", "closed won", "ClosedWon", "closedwon", "Closed_Won", "Closed/Won", "6 - Closed Won", "Won", "WON (100%)", "Deal won"]),
    ("lost", ["Closed Lost", "ClosedLost", "Lost", "Lost - price", "Closed Lost to competitor", "Disqualified", "Cancelled", "Canceled", "Abandoned",
              "Not won", "Not Won", "Closed - not won", "Unwon"]),
    ("open", ["Open", "Prospect", "Qualification", "Demo 2", "Proposal", "Negotiation/Review", "Contract", "Closing", "Verbal commit", "On hold", "Wonder", "Lostock"]),
    (None, ["", "Closed", "Close", "Won/Lost", "No longer won", "Nearly won", "Won - pending legal", "Lost - win back", "Not lost", "Won't proceed", "Won\u2019t proceed",
            "Signed", "Dead", "Rejected", "Declined", "No decision", "Expired", "Withdrawn", "Archived", "Completed", "Contract signed", "7", "\u0645\u063a\u0644\u0642"]),
])
def test_a_stage_name_is_read_or_asked_about_never_guessed(status, names):
    """"Not won" was once counted as a win, and "Closed" as an open deal."""
    assert dict(zip(names, node("return I.map(C.guessStatus);", names))) == dict.fromkeys(names, status)


@needs_node
def test_an_unclear_stage_stops_the_review_until_someone_answers():
    deals = HEAD + ROW + ROW.replace("D1", "D2").replace("Proposal", "Dormant and closed").replace(",50,", ",0,")
    asked = review(HEAD + ROW, deals)
    assert asked["data"] is None and asked["errors"] == ["Say whether this stage is open, won or lost: Dormant and closed."]
    end = lambda status: review(deals, deals, status={"Dormant and closed": status})["data"]["records"]["D2"][1]["status"] if status == "open" else \
        "D2" in review(deals, deals, status={"Dormant and closed": status})["data"]["records"]
    assert end("open") == "open" and end("won") is False and end("lost") is False  # a deal closed in both files moves nothing
    assert review(deals, deals, status={"Dormant and closed": ""})["data"] is None  # an unanswered question is not an answer


@needs_node
def test_open_stages_that_look_closed_are_mentioned():
    for chance, said in (("0", True), ("100", True), ("40", False)):
        notes = review(HEAD + ROW, HEAD + ROW + ROW.replace("D1", "D2").replace("Proposal", "Parked").replace(",50,", f",{chance},"))["notes"]
        assert any('Stage "Parked" is read as open, but every deal in it is at ' + chance + "%" in n for n in notes) is said


@needs_node
def test_a_dot_before_three_digits_is_asked_about():
    """50.000 is fifty, or fifty thousand. The wrong guess is wrong by 1,000 times."""
    def export(*amounts):
        return HEAD + "".join(ROW.replace("D1", f"D{i}").replace("1000", f'"{a}"') for i, a in enumerate(amounts))
    end = lambda r: r["data"] and r["data"]["views"][0]["end"]["open"]
    for amounts in (("50.000",), ("50.000", "1000"), ("EUR 50.000",), ("50.000", "1.250.000"), ("50.000", "1.234,56")):
        euro = {"currency": "EUR"} if "EUR" in amounts[0] else {}
        unsure = review(export(*amounts), export(*amounts), **euro)
        assert unsure["data"] is None and any("could mean 50 or 50,000" in e for e in unsure["errors"]), amounts
    both = export("50.000", "1.250.000", "1.234,56", "7")
    told = review(both, both, dots="thousands")
    assert end(told) == str(5_000_000 + 125_000_000 + 123_456 + 700) and any("50.000 is read as 50,000" in n for n in told["notes"])
    assert end(review(export("50.000"), export("50.000"), dots="decimal")) == "5000"
    # Anything that shows the dot is a decimal point settles it, in either file.
    for clear in ("99.50", "1,200", "1,200.500", "1234.567", "0.5"):
        assert end(review(export(clear), export("50.000"))) == "5000", clear
    # Without such an amount there is no question, and nothing changes.
    assert end(review(export("50000"), export("50000"))) == "5000000"
    assert review(export("50000"), export("1.250.000"))["data"] is None


@needs_node
def test_dotted_amounts_match_exact_arithmetic():
    rng = random.Random(3)
    cents = [rng.randint(0, 10 ** rng.randint(1, 15)) for _ in range(500)]
    english = [f"{c // 100:,}.{c % 100:02}" for c in cents]
    continental = [e.translate(str.maketrans(",.", ".,")) for e in english]
    assert node("return I.map(([a,b])=>[String(C.money(a)),String(C.money(b,true))]);", list(zip(english, continental))) == [[str(c)] * 2 for c in cents]


@needs_node
def test_a_probability_may_start_with_its_dot():
    assert node("return I.map(p=>[C.percent(p,false),C.percent(p,true)]);", [".5", "0.5", ".", "5.", "", "-.5", "1..2"]) == [
        [500_000, 50_000_000], [500_000, 50_000_000], *[[None, None]] * 5]


@needs_node
def test_file_problems_are_separate_from_ordinary_notes():
    gone = review(HEAD + ROW, HEAD + ROW.replace("D1", "D2"))
    assert len(gone["alerts"]) == 2 and set(gone["alerts"]) <= set(gone["notes"])
    assert review(HEAD + ROW, HEAD + ROW)["alerts"] == []
    named = (HEAD + ROW).replace("Id,", "Deal Name,", 1)
    assert any("matched by name" in n for n in review(named, named)["notes"])
    assert not any("matched by name" in n for n in review(HEAD + ROW, HEAD + ROW)["notes"])


@needs_node
@pytest.mark.parametrize("headings", [
    "Record Id,Amount,Stage,Closing Date,Deal Owner", "Deal - ID,Deal - Value,Deal - Status,Deal - Expected close date,Deal - Owner",
    "Record ID,Amount,Deal Stage,Close Date,Deal owner", "Opportunity ID,Est. Revenue,Status,Est. Close Date,Owner"])
def test_common_headings_from_other_systems_are_recognised(headings):
    assert set(node("return C.guess(I);", headings.split(","))) == {"id", "amount", "stage", "close", "owner"}


def long_id(short):
    """Salesforce's published rule: one check character per five, from which of them are capitals."""
    bits = ["".join("1" if c.isupper() else "0" for c in reversed(short[i:i + 5])) for i in (0, 5, 10)]
    return short + "".join("ABCDEFGHIJKLMNOPQRSTUVWXYZ012345"[int(b, 2)] for b in bits)


@needs_node
def test_short_and_long_salesforce_ids_are_one_deal():
    assert long_id("00570000001ZwTi") == "00570000001ZwTiAAK"  # a published pair
    rng = random.Random(8)
    letters = "0123456789ABCDEFGHJKLMabcdefghjklm"
    short = ["006" + "".join(rng.choice(letters) for _ in range(12)) for _ in range(40)]
    export = lambda ids: HEAD + "".join(ROW.replace("D1", i) for i in ids)
    result = review(export(short[:30]), export([long_id(s) for s in short[10:]]))
    drivers = {d["key"]: d["count"] for d in result["data"]["views"][0]["drivers"]}
    assert drivers == {"first": 10, "missing": 10}
    assert any("20 deals matched across both" in n for n in result["notes"])
    # Ids that only look alike stay apart, and one deal under both ids in one file is a repeat, not two deals.
    assert review(export(short[:1]), export([short[0] + "AAA"]))["data"]["views"][0]["end"]["count"] == 1
    assert {d["key"] for d in review(export(short[:1]), export([short[0] + "zzz"]))["data"]["views"][0]["drivers"]} == {"first", "missing"}
    both = review(export(short[:1]), export([short[0], long_id(short[0])]))
    assert both["data"]["views"][0]["end"]["count"] == 1 and any("identical repeated rows" in n for n in both["notes"])


@needs_node
def test_gulf_currencies_and_their_third_decimal():
    for code in ("KWD", "BHD", "OMR"):
        rows = HEAD + ROW.replace("1000", f"{code} 1234.500") + ROW.replace("D1", "D2").replace("1000", f"{code} 10.255")
        result = review(rows, rows, currency=code)
        assert result["data"]["views"][0]["end"]["open"] == "124476"  # 1234.50 and 10.26
        assert any("1 deal with an amount rounded to two decimals: D2" in n for n in result["notes"])


@needs_node
def test_dates_are_read_the_same_way_as_the_stage_history():
    from revenue_engine.outlook import InputError, parse_day
    texts = ["2025-12-30", "2025/1/3", "30-Dec-25", "30 December 2025", "Dec 30, 2025", "Dec 30 2025", "30/12/25", "3.4.2026", "03/04/26",
             "30/12/2025 14:05", "2025-12-30T10:00:00Z", "31/04/2026", "3 Foo 2026", "soon", "", "12345", "2025-13-01"]
    for order in ("dmy", "mdy"):
        def python(text):
            try:
                return parse_day(text, order).isoformat()
            except InputError:
                return None
        assert node("return I[0].map(t=>C.isoDate(t,I[1])??null);", [texts, order]) == [python(t) for t in texts]
    assert node("return I.map(v=>C.dateOrder(v));", [["30/12/25"], ["12/30/25"], ["03/04/26"], ["30-Dec-25"]]) == ["dmy", "mdy", None, "dmy"]


@needs_node
def test_a_lone_fraction_among_percentages_is_flagged():
    mixed = HEAD + ROW + ROW.replace("D1", "D2").replace(",50,", ",0.8,")
    assert any("under 1%: D2" in n for n in review(HEAD + ROW, mixed)["notes"])


@needs_node
def test_currency_in_the_amount_is_accepted_when_it_matches():
    dollars = HEAD + ROW.replace("1000", "$1000")
    assert review(dollars, dollars, currency="USD")["data"]["currency"] == "USD"
    assert any("No currency is named" in n for n in review(HEAD + ROW, HEAD + ROW)["notes"])


@needs_node
def test_any_group_reconciles_like_the_published_views():
    got = node("""const t=I.map(C.parse),maps=t.map(x=>C.guess(x.headers));
      const r=C.review(t,{maps,dates:["2026-12-07","2026-12-14"],currency:"AED",status:{},order:"dmy"});
      return r.data.views.map(v=>{const s=C.scoped(r.sides,d=>v.kind==="portfolio"||d[v.kind]===v.name,v.name);
        const {kind,...a}=s,{kind:_,...b}=v;b.name=a.name;return JSON.stringify(a)===JSON.stringify(b);});""", [f["text"] for f in samples()])
    assert len(got) > 5 and all(got)


def test_published_page_and_samples_are_current():
    assert (ROOT / "docs/compare.html").read_text(encoding="utf-8") == page()
    for f in samples():
        assert (ROOT / "examples/crm-exports" / f["name"]).read_bytes() == f["text"].encode()


def test_page_cannot_contact_a_server():
    html = (ROOT / "docs/compare.html").read_text(encoding="utf-8")
    policy = re.search(r'Content-Security-Policy" content="([^"]+)"', html)[1]
    assert "default-src 'none'" in policy and "connect-src" not in policy and "form-action 'none'" in policy
    assert not re.search(r"\bfetch\(|XMLHttpRequest|sendBeacon|WebSocket|localStorage|<script src|<link ", html)


@needs_node
def test_a_missing_next_step_column_is_never_read_as_a_finding():
    head, row = HEAD.replace(",Next Step", ""), ROW.replace(",Call", "")
    deal = review(head + row, head + row)["data"]["records"]["D1"][1]
    assert deal["next"] is None and not deal["high"] and not deal["due_without_step"]
