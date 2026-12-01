from datetime import date, timedelta
from decimal import Decimal
import pytest
from revenue_engine.advanced_commercial import calculate, extract_fields

DAY = date(2026,12,2)


def test_focus_boundaries_and_evidence():
    dates = [DAY-timedelta(days=1), DAY, date(2026,12,31),date(2027,1,1),DAY+timedelta(days=89),DAY+timedelta(days=90)]
    details = [dict(opportunity_id=str(i), status="open", amount_minor_units=10001,
                    close_date=d, forecast_category="Commit" if i%2==0 else "Best Case",
                    opportunity_type="New Customer") for i,d in enumerate(dates)]
    advanced = extract_fields([dict(Id=str(i), Probability=Decimal("50"),NextStep=None if i%2==0 else "test") for i in range(6)])
    m = {"as_of":DAY.isoformat(),"currency":"USD"}
    s = {"open_pipeline_minor_units":60006,"status_counts":{"open":6}}
    r = calculate(m,s,details,advanced)
    assert r["open"]["weighted_minor_units"] == 30003
    assert r["commit_plus_best_case"]["count"] == 6
    assert r["focus_periods"]["current_month_remaining"]["total"]["opportunity_ids"] == ["1","2"]
    assert r["focus_periods"]["next_calendar_month"]["total"]["opportunity_ids"] == ["3"]
    assert r["focus_periods"]["next_90_days_including_today"]["total"]["opportunity_ids"] == ["1","2","3","4"]
    assert r["review_indicators"]["past_due"]["opportunity_ids"] == ["0"]
    assert r["review_indicators"]["missing_next_step"]["count"] == 3
    advanced["0"]["probability"] = None
    assert calculate(m,s,details,advanced)["open"]["weighted_minor_units"] is None
    del advanced["0"]
    with pytest.raises(ValueError,match="population"):
        calculate(m,s,details,advanced)


@pytest.mark.parametrize("p",[-1,101,float("nan"),True])
def test_bad_probability(p):
    with pytest.raises(ValueError):
        extract_fields([dict(Id="x",Probability=p,NextStep=None)])
