import numpy as np
import pandas as pd
import pytest
from revenue_engine.olist_validation import prepare_olist, split_olist, fit_and_evaluate


def _fixture(tmp_path):
    rng = np.random.default_rng(2027)
    records, closes = [], []
    for month, n in [("2018-01", 110), ("2018-02", 100), ("2018-05", 95)]:
        for i in range(n):
            day = 1 + (i % 27)
            date = pd.Timestamp(f"{month}-{day:02d}")
            id_ = f"{month}-{i}"
            origin = "search" if i % 2 else "social"
            records.append((id_, date.strftime("%Y-%m-%d"), "page_a", origin))
            # Synthetic fixture for tests only. Never report as real data.
            if rng.random() < (.32 if origin == "search" else .17):
                closes.append((id_, (date + pd.Timedelta(days=22)).strftime("%Y-%m-%d")))
    m = pd.DataFrame(records, columns=["mql_id","first_contact_date","landing_page_id","origin"])
    c = pd.DataFrame(closes, columns=["mql_id","won_date"])
    mf, cf = tmp_path/"mql.csv", tmp_path/"deals.csv"
    m.to_csv(mf, index=False); c.to_csv(cf,index=False)
    return mf,cf


def test_olist_end_to_end_synthetic_fixture(tmp_path):
    m,c=_fixture(tmp_path)
    data,quality=prepare_olist(m,c,"2018-09-30")
    assert quality["raw_mql"]==305
    parts=split_olist(data)
    preds,scores,meta=fit_and_evaluate(parts,bootstrap=24)
    assert len(scores)==4
    assert len(preds)==95
    assert np.isfinite(scores.brier).all()
    assert all(0<=float(v)<=1 for v in preds.logistic_calibrated)
    assert meta["counts"]["test"]==95


def test_duplicate_mql_fails(tmp_path):
    m,c=_fixture(tmp_path)
    df=pd.read_csv(m);pd.concat([df,df.iloc[[0]]]).to_csv(m,index=False)
    with pytest.raises(ValueError,match="unique"):
        prepare_olist(m,c,"2018-09-30")


def test_immature_labels_and_backward_wins_removed(tmp_path):
    m,c=_fixture(tmp_path)
    df=pd.read_csv(c)
    df.loc[0,"won_date"]="2017-01-01"
    df.to_csv(c,index=False)
    dat,stats=prepare_olist(m,c,"2018-07-01")
    assert stats["invalid_win_before_contact_removed"]==1
    assert (dat.label_mature_date<=pd.Timestamp("2018-07-01")).all()
    assert len(dat)<305


def test_future_only_columns_never_features(tmp_path):
    m,c=_fixture(tmp_path)
    data,_=prepare_olist(m,c,"2018-09-30")
    parts=split_olist(data)
    _,_,meta=fit_and_evaluate(parts,bootstrap=4)
    assert set(meta["observed_features"]) == {"origin","weekday"}
    assert "won_date" not in meta["observed_features"]
    assert "lead_type" not in meta["observed_features"]


def test_olist_real_study_report_from_synthetic_fixture(tmp_path):
    """Report builder works without requiring/distributing original real data."""
    import json
    from revenue_engine.olist_reporting import generate_report
    m, c = _fixture(tmp_path)
    data, quality = prepare_olist(m, c, '2018-09-30')
    parts = split_olist(data)
    preds, scores, meta = fit_and_evaluate(parts, bootstrap=10)
    out = tmp_path / 'results'
    out.mkdir()
    preds.to_csv(out / 'olist_test_predictions.csv', index=False)
    scores.to_csv(out / 'olist_test_metrics.csv', index=False)
    (out / 'olist_manifest.json').write_text(json.dumps({'quality': quality, 'design': meta}))
    r = generate_report(out/'olist_test_predictions.csv', out/'olist_test_metrics.csv',
                        out/'olist_manifest.json', m, c, out, bootstrap=20)
    assert len(r['paired_comparisons']) == 3
    assert (out/'olist_real_data_findings.md').exists()
    assert (out/'olist_test_brier.png').stat().st_size > 1000
    assert (out/'olist_cohort_rate_shift.png').stat().st_size > 1000
    assert 'mql.csv' in r['source_sha256']


def test_paired_brier_identical_models_have_zero_difference():
    from revenue_engine.olist_reporting import paired_brier_delta_ci
    p = pd.DataFrame({
        'recorded_win_within_60d': [0, 1, 1, 0],
        'a': [.1, .5, .4, .2],
        'b': [.1, .5, .4, .2],
    })
    result = paired_brier_delta_ci(p, 'a', 'b', n=30)
    assert result['brier_a_minus_b'] == 0.0
    assert result['bootstrap_95pct_ci'] == [0.0, 0.0]
