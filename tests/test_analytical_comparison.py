from datetime import datetime
from types import SimpleNamespace
import pytest
from revenue_engine.lead_workspace import LeadAnalyst, CommercialWorkspace
from revenue_engine.assistant.analytical_comparison import compare
from revenue_engine.assistant.analyst_workspace import dispatch, render_page

def workspace():
    rows=[]
    for country,flags in [("Saudi Arabia",[True,True,False]),("Qatar",[True,False,False]),("Oman",[False])]:
        for i,flag in enumerate(flags):
            rows.append({"lead_id":f"{country}-{i}","created_date_gst":"2026-12-01",
                         "is_converted":flag,"converted_opportunity_id":None,
                         "country":country,"lead_source":"Other","owner_id":"u"})
    lead=LeadAnalyst(rows,datetime.fromisoformat("2026-12-06T12:00:00+04:00"),{"limitations":[]})
    return CommercialWorkspace(SimpleNamespace(day=lead.day,currency="USD",allowed={}),lead)

def request(**kw):
    return {"metric":"lead_conversion","dimension":"lead_country","values":["Saudi Arabia","Qatar"],"filters":{},**kw}

def test_rates_and_disjoint_evidence():
    a=workspace()
    r=dispatch(a,{"comparison":request()})
    g=r["comparison"]["groups"]
    assert g[0]["value"]=="66.67%" and g[1]["value"]=="33.33%"
    assert g[1]["difference_from_first"]=="-33.33 pp"
    assert len(r["evidence"])==6
    assert r["source"]=="synthetic_salesforce_lead_snapshot"
    assert "compareForm" in render_page(a,"token")

def test_empty_denominator_not_zero():
    r=compare(workspace(),request(filters={"lead_period":"last_month"}))
    assert all(g["value"]=="Unavailable" and g["difference_raw"] is None for g in r["comparison"]["groups"])

@pytest.mark.parametrize("kwargs",[
    {"values":["Qatar","Qatar"]},{"values":["Qatar","Unknown"]},
    {"filters":{"lead_country":"Oman"}},{"filters":{"metric":"lead_count"}},
    {"dimension":"market"},{"metric":"duplicate_screen"},{"filters":{"period":"all"}},
])
def test_invalid_comparison(kwargs):
    with pytest.raises(ValueError):
        compare(workspace(),request(**kwargs))

def test_money_comparison():
    from datetime import date
    class Opp:
        day=date(2026,12,2)
        currency="USD"
        allowed={"market":["Saudi Arabia","Qatar"]}
        def query(self,q):
            amount={"Saudi Arabia":340450000,"Qatar":100000000}[q["market"]]
            return {"status":"ok","source":"verified_synthetic_salesforce_snapshot","as_of":"2026-12-02","currency":"USD",
                    "metrics":{"amount_minor_units":amount,"count":1},
                    "evidence":[{"opportunity_id":q["market"]}],"limitations":[]}
    r=compare(Opp(),request(metric="open_pipeline",dimension="market"))
    assert r["comparison"]["groups"][1]["difference_raw"]=="-240450000"
    assert r["currency"]=="USD"

def test_management_summary_rate_direction_and_counts():
    r=compare(workspace(),request())
    assert "Saudi Arabia: lead conversion rate is 66.67% (2 of 3 leads)." in r["answer"]
    assert "Qatar: 33.33% (1 of 3 leads)." in r["answer"]
    assert "33.33 percentage points lower than Saudi Arabia." in r["answer"]
    assert any("rounded once to two decimal places" in s for s in r["limitations"])
    r=compare(workspace(),request(values=["Qatar","Saudi Arabia"]))
    assert "33.33 percentage points higher than Qatar." in r["answer"]

def test_management_summary_unavailable():
    r=compare(workspace(),request(filters={"lead_period":"last_month"}))
    assert "unavailable (no leads in the selected cohort)" in r["answer"]
    assert "A difference cannot be calculated" in r["answer"]
    assert "0.00%" not in r["answer"]

def test_management_summary_count_tie_and_multiple_groups():
    r=compare(workspace(),request(metric="lead_count",values=["Saudi Arabia","Qatar","Oman"]))
    assert "Same reported value as Saudi Arabia." in r["answer"]
    assert "2 leads lower than Saudi Arabia." in r["answer"]
    assert len(r["comparison"]["groups"])==3

def test_management_summary_linked_rate():
    r=compare(workspace(),request(metric="lead_to_opportunity"))
    assert "0.00% (0 of 3 leads)" in r["answer"]
    assert "Same reported value" in r["answer"]

def test_management_summary_money():
    from revenue_engine.assistant.management_summary import summarize_comparison
    rows=[{"group":"A","raw_value":10000,"value":"USD 100.00","difference_raw":"0"},
          {"group":"B","raw_value":11000,"value":"USD 110.00","difference_raw":"1000"}]
    answer=summarize_comparison("weighted_pipeline",rows,"USD")
    assert "weighted pipeline is USD 100.00" in answer
    assert "higher than A" in answer
    assert "10.00" in answer


@pytest.mark.parametrize("numerator,denominator,expected", [
    (1,3,"0.33"),(-1,3,"-0.33"),(1,200,"0.01"),(-1,200,"-0.01"),
    (1,201,"0.00"),(-1,201,"0.00"),(0,1,"0.00"),
])
def test_exact_difference_rounding(numerator,denominator,expected):
    from fractions import Fraction
    from revenue_engine.assistant.analytical_comparison import round_percentage_points
    assert str(round_percentage_points(Fraction(numerator,denominator))) == expected

def test_weighted_missing_probability_explanation():
    from revenue_engine.assistant.management_summary import summarize_comparison
    groups=[{"group":"A","raw_value":10000,"value":"USD 100.00","difference_raw":"0"},
            {"group":"B","raw_value":None,"value":"Unavailable","difference_raw":None,
             "metrics":{"count":3,"probability_covered_count":2}}]
    answer=summarize_comparison("weighted_pipeline",groups,"USD")
    assert "CRM probability present for 2 of 3 opportunities" in answer
    assert "no leads" not in answer
    assert "difference cannot be calculated" in answer

def test_subprecision_rate_difference_not_an_exact_tie():
    from revenue_engine.assistant.management_summary import summarize_comparison
    groups=[{"group":"A","raw_value":"1.00","value":"1.00%","difference_raw":"0.00",
             "metrics":{"leads":10000,"converted_leads":100}},
            {"group":"B","raw_value":"1.00","value":"1.00%","difference_raw":"0.00",
             "difference_exact_zero":False,"metrics":{"leads":100000,"converted_leads":1001}}]
    assert "rounds to 0.00 percentage points" in summarize_comparison("lead_conversion",groups,None)
