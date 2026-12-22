from datetime import date
import pytest
from revenue_engine.grounded_query import Analyst


def fixture():
    rows=[dict(opportunity_id="a",account_id="x",owner_id="u",market="Qatar",status="open",
          amount_minor_units=10001,forecast_category="Commit",opportunity_type="New Customer",close_date=date(2026,12,3)),
          dict(opportunity_id="b",account_id="y",owner_id="u",market="Oman",status="open",
          amount_minor_units=20000,forecast_category="Pipeline",opportunity_type="New Customer",close_date=date(2027,1,3))]
    return Analyst({"as_of":"2026-12-02","currency":"USD"},{"open_pipeline_minor_units":30001,"status_counts":{"open":2}},
        rows,{"a":{"probability":"50","next_step_present":False},"b":{"probability":"25","next_step_present":True}})


def test_exact_queries_and_grounding():
    a=fixture()
    r=a.ask("What is our open pipeline?")
    assert r["metrics"]["amount_minor_units"]==30001
    assert len(r["evidence"])==2
    assert a.ask("What is our weighted pipeline?")["metrics"]["weighted_minor_units"]==10001
    assert a.ask("Which opportunities should I prioritise?")["metrics"]["amount_minor_units"]==10001
    assert a.ask("What is our commit pipeline this month?")["metrics"]["count"]==1
    assert a.query({"metric":"open_pipeline","market":"Oman","period":"next_calendar_month"})["metrics"]["amount_minor_units"]==20000
    assert a.ask("Are there any potential duplicates?")["metrics"]["candidate_group_count"]==0
    assert a.ask("What was our revenue last week?")["status"]=="unavailable"
    assert a.ask("What is our open pipeline in Bahrain?")["status"]=="unavailable"


def test_invalid_filters_fail_closed():
    a=fixture()
    for q in [{"metric":"write"},{"metric":"open_pipeline","market":"unknown"},
              {"metric":"open_pipeline","priority":"high"},{"metric":"duplicate_screen","period":"all"},
              {"metric":"open_pipeline","sql":"SELECT *"}]:
        with pytest.raises(ValueError):
            a.query(q)


def test_missing_probability_not_zero():
    a=fixture()
    a.advanced["a"]["probability"]=None
    assert a.query({"metric":"weighted_pipeline"})["metrics"]["weighted_minor_units"] is None


@pytest.mark.parametrize("operator,threshold,ids",[
    ("gt","25",["a"]),("gte","25",["a","b"]),("lt","50",["b"]),
    ("lte","50",["a","b"]),("eq","50.0",["a"]),("gt","100",[]),
])
def test_exact_probability_boundaries(operator,threshold,ids):
    a=fixture()
    r=a.query({"metric":"open_pipeline","probability_operator":operator,"probability_threshold":threshold})
    assert r["status"]=="ok"
    assert sorted(x["opportunity_id"] for x in r["evidence"])==ids
    assert all("probability" in x for x in r["evidence"])

def test_advanced_filters_combine_and_weighted_reconciles():
    r=fixture().query({"metric":"weighted_pipeline","probability_operator":"gte","probability_threshold":"25","next_step":"present","market":"Oman"})
    assert r["metrics"]["amount_minor_units"]==20000
    assert r["metrics"]["weighted_minor_units"]==5000
    assert r["metrics"]["count"]==1
    assert r["evidence"][0]["next_step_present"] is True
    assert r["evidence"][0]["probability"]=="25"
    assert fixture().query({"metric":"open_pipeline","next_step":"missing"})["metrics"]["amount_minor_units"]==10001

def test_missing_probability_prevents_exact_threshold_total():
    a=fixture()
    a.advanced["a"]["probability"]=None
    r=a.query({"metric":"open_pipeline","probability_operator":"gt","probability_threshold":"25"})
    assert r["status"]=="unavailable"
    assert r["metrics"]=={"candidate_count":2,"missing_probability_count":1}
    assert r["evidence"]==[]
    r=a.query({"metric":"open_pipeline","probability_operator":"gte","probability_threshold":"25","next_step":"present"})
    assert r["status"]=="ok" and r["metrics"]["count"]==1

@pytest.mark.parametrize("filters",[
    {"probability_threshold":"50"},{"probability_operator":"gt"},
    {"probability_operator":"invalid","probability_threshold":"50"},
    *[{"probability_operator":"gte","probability_threshold":x} for x in ("NaN","Infinity","101","-1","1e1","50%",True,50,None)],
    {"next_step":True},{"next_step":"unknown"}
])
def test_advanced_filters_fail_closed(filters):
    with pytest.raises(ValueError):
        fixture().query({"metric":"open_pipeline",**filters})

def test_advanced_filters_not_allowed_for_other_metrics():
    for metric in ("duplicate_screen","review_queue"):
        with pytest.raises(ValueError):
            fixture().query({"metric":metric,"next_step":"present"})
