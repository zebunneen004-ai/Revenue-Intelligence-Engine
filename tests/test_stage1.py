from pathlib import Path
import yaml
from revenue_engine.simulate import generate, clean_for_model
from revenue_engine.qa import validate

ROOT = Path(__file__).resolve().parents[1]


def _small_cfg():
    cfg = yaml.safe_load((ROOT / "config" / "mvp.yaml").read_text())
    cfg["simulation"]["n_accounts"] = 80
    cfg["simulation"]["n_reps"] = 8
    cfg["simulation"]["n_opportunities"] = 220
    return cfg


def test_deterministic_seed():
    cfg = _small_cfg()
    a = generate(cfg).opportunities
    b = generate(cfg).opportunities
    assert a.equals(b)


def test_clean_tables_pass_qa():
    result = generate(_small_cfg())
    errors = validate(clean_for_model(result))
    assert errors == []


def test_hidden_ground_truth_not_in_clean_tables():
    result = generate(_small_cfg())
    clean = clean_for_model(result)
    for df in clean.values():
        assert not any(c.startswith("hidden_") or c.startswith("true_") for c in df.columns)


def test_simulator_contains_non_markov_signals():
    result = generate(_small_cfg())
    assert (result.ground_truth["regression_count"] > 0).any()
    sh = result.stage_history
    # At least one non-terminal stage should be visited more than once by an opportunity.
    counts = sh[~sh["stage"].str.startswith("Closed")].groupby(["opportunity_id", "stage"]).size()
    assert (counts > 1).any()


def test_missing_account_reference_is_rejected():
    tables=clean_for_model(generate(_small_cfg()))
    tables['opportunities'].loc[tables['opportunities'].index[0],'account_id']='INVALID_ACCOUNT'
    assert 'opportunities reference nonexistent accounts' in validate(tables)
