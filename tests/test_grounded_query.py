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
