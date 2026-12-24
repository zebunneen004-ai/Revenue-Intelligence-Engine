"""Exports laid out as real CRMs save them. Every total here was worked out by hand or by separate Python."""
from decimal import Decimal
import random

import pytest

from test_csv_review import needs_node, node, review

SALESFORCE = '''"All Opportunities"
"Filtered By:"
"  Show: All opportunities"

"Opportunity Name","Account Name","Stage","Amount","Created Date","Close Date","Opportunity Owner","Last Activity"
"Acme renewal","Acme, Inc.","Prospecting","USD 10,000.00","9/1/2026","12/20/2026","Jo Lee","11/25/2026"
"Beta expansion","Beta","Closed Won","USD 25,000.00","6/1/2026","10/1/2026","Jo Lee","10/1/2026"
"Gamma new","Gamma","Closed Lost","USD 5,000.00","5/1/2026","8/1/2026","Kim Park","7/1/2026"
"Delta new","Delta","Negotiation/Review","USD 40,000.50","4/1/2026","9/30/2026","Kim Park","8/1/2026"

"Grand Totals (4 records)","","","USD 80,000.50"

"Confidential Information - Do Not Distribute"
"Copyright (c) 2000-2026 salesforce.com, inc. All rights reserved."
'''
HUBSPOT = '''Record ID,Deal Name,Deal Stage,Amount,Create Date,Close Date,Deal owner,Pipeline
100,Bluebird,Appointment Scheduled,,2026-02-26,2026-04-06,Dana Levi,Sales
101,Acme,Presentation Scheduled,1500.25,2026-03-23,,Dana Levi,Sales
102,Orbit,Closed Won,900,2026-03-23,2026-06-22,,Sales
103,Kite,Contract Sent,2000,2026-03-23,2026-12-30,,Sales
'''
HUBSPOT_API = '''hs_object_id,dealname,pipeline,dealstage,amount,deal_currency_code,createdate,closedate
900,Berg,default,closedlost,5100.0,EUR,2026-03-11 22:36:07,2026-05-10 22:36:07
901,Sued,default,contractsent,2300.0,EUR,2025-11-08 20:35:59,
902,Rhein,default,appointmentscheduled,700.5,EUR,2025-11-08 20:35:59,2026-12-23 20:35:59
'''
PIPEDRIVE = '''Deal - ID,Deal - Title,Deal - Value,Deal - Currency of Value,Deal - Stage,Deal - Status,Deal - Owner,Deal - Expected close date,Deal - Last activity date
1,Northwind,12000,EUR,Qualified,Open,Ana Ruiz,2026-12-20,2026-11-28
2,Bluebird,8000,EUR,Demo Scheduled,Open,Ana Ruiz,,2026-09-02
3,Orbit,20000,EUR,Negotiations Started,Won,Ben Katz,2026-09-20,2026-09-18
4,Kite,5000,EUR,Qualified,Lost,Ana Ruiz,2026-07-01,2026-07-01
'''


@needs_node
@pytest.mark.parametrize("text, currency, order, count, total, said", [
    pytest.param(SALESFORCE, "USD", "mdy", 2, "5000050", ["3 title lines", "3 footer lines"], id="Salesforce formatted report"),
    pytest.param(HUBSPOT, "AED", "dmy", 3, "350025", ["1 deal open with no close date: 101", "1 deal open with no amount, counted as zero: 100"], id="HubSpot export"),
    pytest.param(HUBSPOT_API, "EUR", "dmy", 2, "300050", ["No owner column", "1 deal open with no close date: 901"], id="HubSpot API"),
    pytest.param(PIPEDRIVE, "EUR", "dmy", 2, "2000000", ["1 deal open with no close date: 2"], id="Pipedrive export")])
def test_exports_open_as_the_crm_saves_them(text, currency, order, count, total, said):
    result = review(text, text, currency=currency, order=order)
    assert result["errors"] == []
    whole = result["data"]["views"][0]
    assert (whole["end"]["count"], whole["end"]["open"], whole["open_delta"]) == (count, total, "0")
    for words in said:
        assert any(words in n for n in result["notes"]), words


@needs_node
def test_nothing_doubtful_is_guessed():
    deleted = PIPEDRIVE.replace("8000,EUR,Demo Scheduled,Open", "8000,EUR,Demo Scheduled,Deleted")
    assert any("Deleted" in e for e in review(deleted, deleted, currency="EUR")["errors"])
    wrong = HUBSPOT.replace("2026-12-30", "31/02/2026")
    assert any("Cannot read the close date for 103 (31/02/2026)" in e for e in review(wrong, wrong)["errors"])
    subtotal = SALESFORCE.replace('"Gamma new"', '"Subtotal","","","USD 35,000.00","","","",""\n"Gamma new"')
    assert any("totals, not deals: Subtotal" in e for e in review(subtotal, subtotal, currency="USD", order="mdy")["errors"])
    # A code such as STAGE-15 or 101 says nothing about whether the deal is open. "Stage 2 - Demo" does.
    assert node("return I.map(C.guessStatus);", ["STAGE-15", "101", "Stage 2", "Stage 2 - Demo"]) == [None, None, None, "open"]
    # Words that often mean a deal is over are asked about too. A plain sales stage is not.
    asked = ["Order confirmed", "Live", "Unqualified", "No budget", "Onboarding"]
    assert node("return I.map(C.guessStatus);", [*asked, "Discovery", "Negotiation", "On hold"]) == [None] * 5 + ["open"] * 3
    assert any("Stages read as open: Appointment Scheduled, Contract Sent, Presentation Scheduled." in n for n in review(HUBSPOT, HUBSPOT)["notes"])
    # A deal called Total is still a deal.
    named = HUBSPOT.replace("Record ID,Deal Name", "Deal Name,Name").replace("101,Acme", "Total Energies,Acme")
    assert review(named, named)["data"]["views"][0]["end"]["count"] == 3


@needs_node
def test_typing_nothing_is_not_a_next_step():
    says = ["N/A", "n/a", "None", "TBD", "-", " ", "no next step", "Call Ana", "No-show, call again"]
    assert node("return I.map(s => C.NOTHING.test(s.trim()));", says) == [True] * 7 + [False] * 2


@needs_node
def test_several_pipelines_in_one_file_are_pointed_out():
    two = HUBSPOT.replace("2000,2026-03-23,2026-12-30,,Sales", "2000,2026-03-23,2026-12-30,,Investors")
    assert any("2 pipelines, added together: Investors, Sales" in a for a in review(two, two)["alerts"])
    assert not any("pipelines" in a for a in review(HUBSPOT, HUBSPOT)["alerts"])


@needs_node
def test_messy_files_still_add_up():
    """Random blanks, title lines, totals, separators and written amounts. A separate sum checks each one."""
    rng = random.Random(24)
    for _ in range(60):
        sep = rng.choice([",", ";", "\t"])
        heads = ["Deal ID", "Deal Stage", "Amount", "Close Date", "Region"] + (["Deal owner"] if rng.random() < 0.7 else [])
        sides, expected = [], []
        ids = rng.sample(range(1000), 40)
        for side in (ids[:30], ids[10:]):
            lines, open_total, count = [], Decimal(0), 0
            for i in side:
                stage = rng.choice(["Demo", "Proposal", "Closed Won", "Closed Lost"])
                value = Decimal(rng.randrange(1, 10**8)) / 100
                text = rng.choice(["", f"{value}", f"{value:,.2f}", f"AED {value:,.2f}", f" {value} "])
                if stage in ("Demo", "Proposal"):
                    count += 1
                    open_total += value if text else 0
                cells = [str(i), stage, text, rng.choice(["", "2026-12-30", "30 Dec 2026"]), rng.choice(["", "Oman", "UAE"]), rng.choice(["", "Ana"])][:len(heads)]
                lines.append(sep.join(f'"{c}"' for c in cells))
            total = [sep.join(['"Grand Total"', '""', f'"{open_total}"'])] if rng.random() < 0.5 else []
            title = ['"Pipeline report"', '"As of today"', ""] if rng.random() < 0.5 else []
            sides.append("\r\n".join([*title, sep.join(heads), *lines, *total, "", '"Confidential"']))
            expected.append((count, str(int(open_total * 100))))
        result = review(*sides)
        assert result["errors"] == [], result["errors"]
        for view_kind in ("portfolio", "market", "owner"):
            views = [v for v in result["data"]["views"] if v["kind"] == view_kind]
            got = [(sum(v[k]["count"] for v in views), str(sum(int(v[k]["open"]) for v in views))) for k in ("start", "end")]
            assert got == expected, view_kind
