"""Conditional DGP Monte Carlo reference, isolated from CRM-model features.

The oracle conditions on the simulator's hidden causal state *at the last
stage-event boundary before each snapshot*, and on survival to the snapshot.
It does NOT use the original realized waiting time, RNG state, final outcome,
or revisions that occur after the snapshot. All future randomness is redrawn.

Important: this estimates a conditional expectation of won revenue (suitable
for squared-error forecasting), not the conditional median that minimizes MAE.
"""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
from scipy.stats import norm

from .simulate import STAGES, sigmoid, generate, clean_for_model
from .snapshots import build_snapshots

BASE_DAYS = {"Prospect":18,"Develop":28,"Propose":24,"Contract":16}


def draw_residual_wait(rng:np.random.Generator, stage:str, *, visits:int,
        regressions:int, friction:float,intent:float,skill:float,at:pd.Timestamp,
        shift:pd.Timestamp, scfg:dict, elapsed:int) -> int:
    """Sample the *original total* discrete stage visit duration given W > elapsed.

    The simulator uses int(clip(LogNormal(mu, .42), 2, 180)). The strict
    condition W>elapsed becomes raw LogNormal >= elapsed+1 for elapsed>=2.
    """
    if elapsed>=180:
        raise ValueError("Stage visit exceeded 180-day simulator waiting-time cap")
    h=1 + 0.17*regressions + 0.08*max(visits-1,0)
    cycle = scfg["regime_post_cycle_multiplier"] if at>=shift else 1.0
    mult=np.exp(.13*friction-.10*intent-.08*skill)
    mu=float(BASE_DAYS[stage]*h*cycle*mult)
    if elapsed<2:
        raw=float(rng.lognormal(np.log(mu), .42))
    else:
        z0=math.log((elapsed+1)/mu)/.42
        tail=float(norm.sf(z0))
        if tail<=0:
            raise ValueError("Impossible conditional duration given current state")
        u=float(rng.random())
        z=float(norm.isf(max(np.nextafter(0.,1.),u*tail)))
        raw=float(np.exp(np.log(mu)+.42*z))
    return int(np.clip(raw,2,180))


def _transition(rng, stage, regressions, streak, visits, amount, hidden, at, shift,scfg):
    """Same outcome transition kernel and random draws as `simulate.generate`."""
    intent,budget,friction,skill=hidden
    stage_idx=STAGES.index(stage)
    penalty=math.log(float(scfg["regime_post_conversion_multiplier"])) if at>=shift else 0.0
    progress_logit=(-.05+.62*intent+.30*budget+.22*skill-.24*friction
        +.16*streak-.38*regressions-.17*max(visits[stage]-1,0)
        +penalty-.06*math.log1p(amount/100000))
    p_progress=sigmoid(progress_logit)
    p_loss=sigmoid(-1.85-.48*intent-.28*budget+.30*friction+.16*regressions-penalty)
    p_regress=.02 if stage_idx==0 else min(.06+.04*regressions+.03*max(visits[stage]-1,0),.26)
    draw=float(rng.random())
    if stage=="Contract":
        p_win=sigmoid(.45+.72*intent+.40*budget+.20*skill-.30*friction+penalty-.18*regressions)
        p_lose_contract=min(.55,.20+.30*(1-p_win))
        if draw<p_win: return stage,"Closed Won",regressions,streak
        if draw<p_win+p_lose_contract: return stage,"Closed Lost",regressions,streak
        if draw<p_win+p_lose_contract+p_regress: return "Propose",None,regressions+1,0
        return stage,None,regressions,max(streak-1,0)
    if draw<p_loss: return stage,"Closed Lost",regressions,streak
    if draw<p_loss+(1-p_loss)*p_progress:
        skip=1 if (stage_idx<=1 and rng.random()<.08+.04*max(intent,0)) else 0
        return STAGES[min(stage_idx+1+skip,len(STAGES)-1)],None,regressions,streak+1
    if draw<p_loss+(1-p_loss)*p_progress+p_regress:
        if stage_idx>0: return STAGES[stage_idx-1],None,regressions+1,0
        return stage,None,regressions,streak
    return stage,None,regressions,max(streak-1,0)


def continue_one(rng:np.random.Generator, state:dict, snapshot:pd.Timestamp,
                 scfg:dict, horizon:int=60) -> tuple[bool,float]:
    """Independent future of one open deal; no access to realized future labels."""
    stage=str(state['stage'])
    entered=pd.Timestamp(state['entered_at'])
    snapshot=pd.Timestamp(snapshot)
    if stage not in STAGES or entered>snapshot:
        raise ValueError("Invalid oracle checkpoint: stage/event after snapshot")
    elapsed=int((snapshot-entered).days)
    visits={name:int(state[f'stage_visits_{name.lower()}']) for name in STAGES}
    regressions=int(state['regressions']); streak=int(state['progression_streak'])
    amount=float(state['current_amount']); event_idx=int(state['event_index'])
    hidden=tuple(float(state[n]) for n in ["hidden_intent", "hidden_budget_quality",
        "hidden_procurement_friction", "hidden_rep_skill"])
    shift=(pd.Timestamp(scfg['regime_shift_date']) if bool(scfg.get('regime_shift_enabled',False))
           else pd.Timestamp('2099-01-01'))
    end=pd.Timestamp(scfg['end_date'])
    horizon_end=snapshot+pd.Timedelta(days=horizon)
    first=True
    while event_idx<30 and entered<end:
        if first and event_idx==29:
            # The finite simulator ends after event index 29 even if that
            # transition did not close the deal. No next stage-entry record is
            # emitted in that case. Sample possible past transitions, rejecting
            # trajectories that would already have closed by the snapshot.
            # A surviving completed final transition means zero future wins.
            for _attempt in range(10000):
                candidate_wait=draw_residual_wait(rng,stage,visits=visits[stage],
                    regressions=regressions,friction=hidden[2],intent=hidden[0],
                    skill=hidden[3],at=entered,shift=shift,scfg=scfg,elapsed=0)
                candidate_time=min(entered+pd.Timedelta(days=candidate_wait),end)
                if candidate_time>snapshot or candidate_time>=end:
                    w=candidate_wait
                    break
                candidate_amount=amount
                duration=max((candidate_time-entered).days,1)
                if rng.random()<float(scfg['amount_revision_probability'])*min(duration/45,1.):
                    factor=float(np.clip(rng.lognormal(0.,.13),.65,1.45))
                    candidate_amount=float(np.clip(amount*factor,2500,2_000_000))
                _st, past_closed, _regr, _streak=_transition(rng,stage,regressions,
                    streak,visits,candidate_amount,hidden,candidate_time,shift,scfg)
                if past_closed is None:
                    return False,0.0  # Already exhausted 30-event limit.
                # A closed past trajectory contradicts observing this deal open.
            else:
                raise RuntimeError('Could not sample a surviving event-limit path')
        else:
            w=draw_residual_wait(rng,stage,visits=visits[stage],regressions=regressions,
                friction=hidden[2],intent=hidden[0],skill=hidden[3],at=entered,
                shift=shift,scfg=scfg,elapsed=elapsed if first else 0)
        first=False
        next_time=min(entered+pd.Timedelta(days=w),end)
        if next_time>horizon_end or next_time>=end:
            return False,0.0
        span_days=max((next_time-entered).days,1)
        # Amount revisions happen at next_time *before* the next transition.
        if rng.random()<float(scfg['amount_revision_probability'])*min(span_days/45,1.0):
            factor=float(np.clip(rng.lognormal(0.,.13),.65,1.45))
            amount=float(np.clip(amount*factor,2500,2_000_000))
        new_stage,closed,regressions,streak=_transition(rng,stage,regressions,
            streak,visits,amount,hidden,next_time,shift,scfg)
        if closed:
            return (closed=="Closed Won",amount if closed=="Closed Won" else 0.0)
        entered=next_time
        stage=new_stage
        event_idx+=1
        if event_idx<30:
            visits[stage]+=1
    return False,0.0


def prepare_checkpoint_rows(snaps:pd.DataFrame, journal:pd.DataFrame)->pd.DataFrame:
    """As-of match only causal journal entries; keep future labels in separate columns."""
    # Hard input boundary: only CRM keys/date/stage are allowed into the
    # counterfactual continuation. Future labels/final outcomes never enter.
    required=['opportunity_id','snapshot_date','stage']
    base=snaps[required].copy().reset_index(drop=True)
    base['_index']=np.arange(len(base))
    base['snapshot_date']=pd.to_datetime(base.snapshot_date)
    j=journal.copy();j['entered_at']=pd.to_datetime(j.entered_at)
    left=base.sort_values(['snapshot_date','opportunity_id'])
    right=j.sort_values(['entered_at','opportunity_id'])
    joined=pd.merge_asof(left,right,left_on='snapshot_date',right_on='entered_at',
        by='opportunity_id',direction='backward',allow_exact_matches=True,
        suffixes=('','_internal'))
    if joined.entered_at.isna().any(): raise ValueError('Missing oracle state at snapshot')
    if (joined.entered_at>joined.snapshot_date).any():raise ValueError('Future state leaked into oracle')
    if (joined.stage !=joined.stage_internal).any():
        raise ValueError('CRM-stage/journal mismatch')
    return joined.sort_values('_index').reset_index(drop=True)


def score_rows(rows:pd.DataFrame, scfg:dict, *,mc:int=512,seed:int=917)->pd.DataFrame:
    if mc<2:raise ValueError('mc must be >=2')
    gen=np.random.default_rng(seed)
    results=[]
    for rec in rows.to_dict('records'):
        # independent child stream for each open opportunity/snapshot
        rng=np.random.default_rng(int(gen.integers(1,2**63-1)))
        wins=0; sum_rev=0.; sum_rev2=0.
        for _ in range(mc):
            won,rev=continue_one(rng,rec,pd.Timestamp(rec['snapshot_date']),scfg,60)
            wins+=int(won);sum_rev+=rev;sum_rev2+=rev*rev
        p=wins/mc; v=sum_rev/mc
        results.append({"opportunity_id":rec['opportunity_id'],
            "snapshot_date":rec['snapshot_date'],"p_won_60d":p,
            "p_mc_se":float(np.sqrt(p*(1-p)/mc)),
            "expected_won_revenue_60d":v,
            "expected_won_revenue_mc_se":float(np.sqrt(max(sum_rev2/mc-v*v,0)/mc)),
            "mc_replicates":mc})
    return pd.DataFrame(results)


def run(root:str|Path='.', *,seed:int=917, opportunities:int=1200,
        mc:int=256, snapshot_dates:int=4) ->dict:
    """Stratified *sample* from the already validated 20k test universe.

    This does NOT yet calculate an all-deal/all-date MAE ceiling.
    """
    root=Path(root).resolve(); cfg=yaml.safe_load((root/'config/scale20k.yaml').read_text())
    test=pd.read_csv(root/'results/mvp_snapshots_60d.csv',parse_dates=['snapshot_date'])
    test=test[test.era.eq('test')].copy()
    if not (root/'data/bronze/oracle_state_history.csv').exists():
        raise FileNotFoundError('Need oracle_state_history.csv: regenerate once with the upgraded simulator.')
    journal=pd.read_csv(root/'data/bronze/oracle_state_history.csv')
    rg=np.random.default_rng(seed)
    unique_dates=sorted(test.snapshot_date.unique())
    chosen=[unique_dates[int(v)] for v in np.linspace(0,len(unique_dates)-1,snapshot_dates,dtype=int)]
    selected=test[test.snapshot_date.isin(chosen)]
    chunks=[]
    each=max(1,opportunities//len(chosen))
    for _,g in selected.groupby('snapshot_date'):
        chunks.append(g.sample(n=min(each,len(g)),random_state=int(rg.integers(2**31))))
    sampled=pd.concat(chunks,ignore_index=True)
    prepared=prepare_checkpoint_rows(sampled,journal)
    scores=score_rows(prepared,cfg['simulation'],mc=mc,seed=seed)
    cols=['opportunity_id','snapshot_date','won_within_60','realized_revenue_60']
    out=scores.merge(sampled[cols],on=['opportunity_id','snapshot_date'],validate='one_to_one')
    pred=pd.read_csv(root/'results/mvp_test_predictions_60d.csv',
                     usecols=['opportunity_id','snapshot_date','candidate_logit_calibrated_prob',
                              'baseline_5_stage_age_logit_prob'])
    pred.snapshot_date=pd.to_datetime(pred.snapshot_date)
    out=out.merge(pred,on=['opportunity_id','snapshot_date'],validate='one_to_one')
    benchmarks=root/'results/benchmarks/benchmark_test_predictions_60d.csv'
    if benchmarks.exists():
        donor=pd.read_csv(benchmarks,usecols=['opportunity_id','snapshot_date',
             'observable_large_sample_prob','hidden_enriched_proxy_prob'])
        donor.snapshot_date=pd.to_datetime(donor.snapshot_date)
        out=out.merge(donor,on=['opportunity_id','snapshot_date'],validate='one_to_one')
    from sklearn.metrics import brier_score_loss
    metrics={"oracle_state_mc_brier":float(brier_score_loss(out.won_within_60,out.p_won_60d)),
        "candidate_brier_same_rows":float(brier_score_loss(out.won_within_60,out.candidate_logit_calibrated_prob)),
        "simple_brier_same_rows":float(brier_score_loss(out.won_within_60,out.baseline_5_stage_age_logit_prob))}
    for c in ['observable_large_sample_prob','hidden_enriched_proxy_prob']:
        if c in out:
            metrics[c+'_brier_same_rows']=float(brier_score_loss(out.won_within_60,out[c]))
    # Paired opportunity-cluster resampling: same deals in every comparison.
    cols=['p_won_60d','candidate_logit_calibrated_prob',
          'baseline_5_stage_age_logit_prob']+[c for c in
          ['observable_large_sample_prob','hidden_enriched_proxy_prob'] if c in out]
    unique,oppi=np.unique(out.opportunity_id.to_numpy(),return_inverse=True)
    yy=out.won_within_60.to_numpy(dtype=float)
    loss={c:(out[c].to_numpy(dtype=float)-yy)**2 for c in cols}
    rgen=np.random.default_rng(seed+101)
    boot=[]
    for _ in range(1000):
        mult=np.bincount(rgen.integers(len(unique),size=len(unique)),minlength=len(unique))
        weights=mult[oppi]; denom=weights.sum()
        b={c:float(np.dot(weights,v)/denom) for c,v in loss.items()}
        boot.append(b)
    bdf=pd.DataFrame(boot)
    intervals={}
    for c in cols[1:]:
        diff=bdf.p_won_60d-bdf[c]
        intervals['oracle_minus_'+c]={'point':metrics['oracle_state_mc_brier']-float(brier_score_loss(yy,out[c])),
            'p2_5':float(diff.quantile(.025)),'p97_5':float(diff.quantile(.975))}
    dest=root/'results/conditional_oracle';dest.mkdir(parents=True,exist_ok=True)
    out.to_csv(dest/'sampled_probability_comparison.csv',index=False)
    bdf.to_csv(dest/'bootstrap_brier.csv',index=False)
    summ={"scope":"Sampled open opportunity-snapshots from the 20k synthetic test universe; CONDITIONAL Monte Carlo, NOT a full-universe revenue-MAE oracle.",
          "sampled_rows":len(out),"selected_dates":list(map(str,chosen)),
          "mc_per_row":mc,"seed":seed,"metrics":metrics,
          "paired_deal_bootstrap_brier_differences":intervals,
          "limitations":"Monte Carlo error and finite sample; the expected won revenue is not the MAE-optimal forecast; oracle journal never enters clean CRM tables."}
    (dest/'summary.json').write_text(json.dumps(summ,indent=2))
    return summ

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--root',default='.');a.add_argument('--seed',type=int,default=917)
    a.add_argument('--opportunities',type=int,default=1200);a.add_argument('--mc',type=int,default=256)
    a.add_argument('--dates',type=int,default=4)
    v=a.parse_args();print(json.dumps(run(v.root,seed=v.seed,opportunities=v.opportunities,mc=v.mc,snapshot_dates=v.dates),indent=2))
