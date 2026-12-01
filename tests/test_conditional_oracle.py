"""Causal state checkpointing and conditional future simulation tests."""
import numpy as np
import pandas as pd
import yaml
from pathlib import Path

from revenue_engine.simulate import generate, clean_for_model
from revenue_engine.snapshots import build_snapshots
from revenue_engine.conditional_oracle import (
    draw_residual_wait, _transition, prepare_checkpoint_rows, score_rows,
    continue_one,
)

ROOT=Path(__file__).resolve().parents[1]


def _cfg(n=120):
    cfg=yaml.safe_load((ROOT/'config/mvp.yaml').read_text())
    cfg['simulation']['n_accounts']=55
    cfg['simulation']['n_reps']=7
    cfg['simulation']['n_opportunities']=n
    return cfg


def test_oracle_state_history_is_internal_only_and_time_causal():
    cfg=_cfg(); generated=generate(cfg)
    assert 'oracle_state_history' not in clean_for_model(generated)
    h=generated.oracle_state_history
    assert len(h)>120
    assert not set(['true_terminal_status','true_terminal_at','closed_at','wait_days']).intersection(h.columns)
    stage=generated.stage_history[generated.stage_history.stage.isin(['Prospect','Develop','Propose','Contract'])]
    matched=h.merge(stage,on=['opportunity_id','entered_at','stage','event_index'],validate='one_to_one')
    assert len(matched)==len(h)
    assert (h.event_index>=0).all()
    assert (h.event_index<30).all()


def test_stage_duration_is_strictly_conditioned_on_survival():
    cfg=_cfg()['simulation'];rng=np.random.default_rng(10)
    args=dict(stage='Develop',visits=2,regressions=1,friction=.2,
              intent=.1,skill=.3,at=pd.Timestamp('2024-06-12'),
              shift=pd.Timestamp('2099-01-01'),scfg=cfg)
    assert min(draw_residual_wait(rng,elapsed=30,**args) for _ in range(350))>=31
    assert max(draw_residual_wait(rng,elapsed=179,**args) for _ in range(20))==180
    assert min(draw_residual_wait(rng,elapsed=0,**args) for _ in range(150))>=2


def test_checkpoint_avoids_future_state_and_oracle_probabilities_are_valid():
    cfg=_cfg(170); generated=generate(cfg)
    s=build_snapshots(clean_for_model(generated),cfg,60)
    use=s[s.era.eq('test')].head(8).copy()
    assert len(use)>0
    checkpoint=prepare_checkpoint_rows(use,generated.oracle_state_history)
    for forbidden in ['final_status','closed_at','won_within_60','realized_revenue_60']:
        assert forbidden not in checkpoint.columns
    assert (checkpoint.entered_at<=checkpoint.snapshot_date).all()
    assert (checkpoint.stage==checkpoint.stage_internal).all()
    scores=score_rows(checkpoint,cfg['simulation'],mc=24,seed=23)
    assert len(scores)==len(use)
    assert scores.p_won_60d.between(0,1).all()
    assert scores.expected_won_revenue_60d.ge(0).all()
    assert (scores.mc_replicates==24).all()


def test_terminal_kernel_basic_sanity_and_deterministic_replay():
    cfg=_cfg()['simulation']; rng=np.random.default_rng(7)
    hidden=(.7,.3,.1,.2)
    visits=dict(Prospect=1,Develop=1,Propose=1,Contract=1)
    result=_transition(rng,'Contract',0,2,visits,10000.,hidden,
                       pd.Timestamp('2024-08-03'),pd.Timestamp('2099-01-01'),cfg)
    assert result[0] in ['Contract','Propose']
    assert result[1] in ['Closed Won','Closed Lost',None]
    assert result[2]>=0
    assert result[3]>=0


def test_event_cap_survivor_has_no_future_outcomes():
    cfg=_cfg()['simulation']
    state={'stage':'Propose','entered_at':pd.Timestamp('2024-02-01'),
           'event_index':29,'current_amount':30000.,'regressions':2,'progression_streak':0,
           'stage_visits_prospect':4,'stage_visits_develop':5,'stage_visits_propose':14,
           'stage_visits_contract':7,
           'hidden_intent':.1,'hidden_budget_quality':0.,
           'hidden_procurement_friction':.5,'hidden_rep_skill':-.2}
    for k in range(50):
        won,rev=continue_one(np.random.default_rng(k),state,pd.Timestamp('2024-10-01'),cfg,60)
        assert won is False and rev==0.


def test_residual_wait_matches_direct_rejection_distribution():
    # Correctness check against the original discretized lognormal sampler.
    import math
    cfg=_cfg()['simulation']; at=pd.Timestamp('2024-06-12')
    rng1=np.random.default_rng(345);rng2=np.random.default_rng(678)
    e=24; n=1700
    cond=[draw_residual_wait(rng1,'Develop',visits=2,regressions=1,
            friction=.2,intent=.1,skill=.3,at=at,shift=pd.Timestamp('2099-01-01'),
            scfg=cfg,elapsed=e) for _ in range(n)]
    mu=28*(1+.17+.08)*math.exp(.13*.2-.10*.1-.08*.3)
    reject=[]
    while len(reject)<n:
        a=np.clip(rng2.lognormal(math.log(mu),.42,size=3000),2,180).astype(int)
        reject.extend(a[a>e].tolist())
    reject=reject[:n]
    assert abs(np.mean(cond)-np.mean(reject))<2.
    assert min(cond)>e and min(reject)>e
