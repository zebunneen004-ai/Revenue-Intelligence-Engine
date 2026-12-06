from datetime import datetime
from types import SimpleNamespace
import pytest
from revenue_engine.lead_workspace import LeadAnalyst, CommercialWorkspace
from revenue_engine.analytical_comparison import compare
from revenue_engine.analyst_workspace import dispatch, render_page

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
    assert g[1]["difference_from_first"]=="-33.34 pp"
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
