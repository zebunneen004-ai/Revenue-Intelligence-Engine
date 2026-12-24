"""The practice case must be fair: the key and the app agree, and the three packets go wrong in the way the key says."""
from fractions import Fraction
import json
from pathlib import Path
import re
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
from test_app import looked_at, needs_node  # noqa: E402

pytest.importorskip("pandas")
import make_pilot_cases as pilot  # noqa: E402


@needs_node
def test_the_key_the_app_and_the_packets_agree(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    out = tmp_path / "A"
    planted, found, forecast = pilot.build("A", out)
    page = lambda name: json.loads(re.search(r'id="data">(.*?)</script>', (out / f"with-the-app/{name}.html").read_text(encoding="utf-8"), re.S)[1])
    see = lambda name, body: looked_at([f["text"] for f in page(name)["files"]], page(name)["forecast"], body)
    got = see("app", "{v:K.view(M),urgent:K.toCheck(M).filter(x=>x.reasons.some(r=>r.serious)).map(x=>x.id),same:K.agreement(M).same,oman:K.forecastFor(M,{market:'Oman'}).data.withheld}")
    cents = lambda x: Fraction(int(x), 100)
    assert [cents(got["v"]["open"][k]) for k in ("start", "end")] == found["open"]
    assert all(abs(cents(got["v"]["weighted"][k]) - w) <= Fraction(1, 200) for k, w in zip(("start", "end"), found["weighted"]))
    names = {"size": "Deal size", "rate": "CRM probability", "won": "Closed Won", "lost": "Closed Lost", "first": "New", "reopen": "Reopened", "missing": "No longer in the export"}
    for c in got["v"]["weighted"]["causes"]:
        assert abs(cents(c["amount"]) - found["causes"][names[c["key"]]]) <= Fraction(1, 200)
    assert got["urgent"] == found["urgent"] and got["same"] and got["oman"] == "small"
    assert forecast["all"]["caution"] and forecast["markets"]["Saudi Arabia"]["caution"] and 250 < found["count"][1] < 350
    before, after = found["deals"]
    owner, moved = "Opportunity Owner", planted["changed owner"]
    assert before[moved][owner] != after[moved][owner] and found["effect"][moved] == 0
    assert planted["disappeared"] not in after and before[planted["reopened"]]["Stage"] == "Closed Lost" and after[planted["reopened"]]["open"]
    gaps = see("packet-1", "{q:K.quality(M).filter(c=>['amount','zero'].includes(c.key)).map(c=>c.ids.length),alerts:M.alerts}")
    assert gaps["q"] == [1, 1] and "has no amount in the later export" in gaps["alerts"][0]
    assert see("packet-3", "[K.view(M).open.end,K.agreement(M).shared,K.forecastFor(M).state]") == [got["v"]["open"]["end"], 0, "withheld"]
    # The app must ask about packet 2. Without the answer that `looked_at` gives, it does.
    probabilities = [r["Probability (%)"] for r in pilot.csv.DictReader((out / "packet-2-later.csv").read_text(encoding="utf-8").splitlines())]
    assert max(map(float, probabilities)) == 1 and "Answer key" in (out / "facilitator/key.md").read_text(encoding="utf-8")
