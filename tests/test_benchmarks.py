"""Benchmark separation and comparison invariants."""
import numpy as np
import pandas as pd

from revenue_engine.benchmarks import OBS_CAT, OBS_NUM, HIDDEN, _features, model


def test_observable_model_cannot_read_hidden_dgp_columns():
    assert not (set(OBS_CAT) | set(OBS_NUM)) & set(HIDDEN)
    obs = model(False)
    names = set(obs.named_steps["pre"].transformers_[0][2]) if hasattr(obs.named_steps["pre"], "transformers_") else set()
    assert not names & set(HIDDEN)
    assert not set(obs.named_steps["pre"].transformers[1][2]) & set(HIDDEN)


def test_feature_selection_is_explicit_and_keeps_future_status_out():
    cols = OBS_CAT + OBS_NUM + HIDDEN
    sample = pd.DataFrame({c:[0.0] for c in cols})
    sample["true_terminal_status"] = ["Closed Won"]
    sample["final_status"] = ["Closed Won"]
    sample["closed_at"] = ["2030-01-01"]
    assert set(_features(sample, False).columns) == set(OBS_CAT + OBS_NUM)
    assert set(_features(sample, True).columns) == set(cols)
    assert "true_terminal_status" not in _features(sample, True)
    assert "final_status" not in _features(sample, False)
    assert "closed_at" not in _features(sample, False)


def test_benchmark_model_probabilities_are_valid():
    base = pd.DataFrame({c:["Prospect","Contract","Develop","Propose"] for c in OBS_CAT})
    for c in OBS_NUM:
        base[c] = np.array([0.0,1.0,2.0,3.0])
    y = np.array([0,1,0,1])
    from revenue_engine.benchmarks import _features
    m = model(False, max_iter=2)
    m.set_params(predictor__min_samples_leaf=1)
    m.fit(_features(base, False),y)
    p=m.predict_proba(_features(base, False))[:,1]
    assert np.isfinite(p).all() and ((p>=0)&(p<=1)).all()
