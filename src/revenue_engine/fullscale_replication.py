"""Resumable independent-universe 10k/20k seed validation.

Fits fixed-preselected logistic hyperparameters, separately on each universe,
with chronological calibration and untouched test. Reports distributions across
seeds. Does not tune to produce a model victory.
"""
from __future__ import annotations
import argparse
import json
import time
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
from .seed_sweep import _one


def summarize(output:pd.DataFrame, n_opportunities:int, first_seed:int, requested:int)->dict:
    pv=output.pivot(index='seed',columns='model',values='revenue_mae')
    bp=output.pivot(index='seed',columns='model',values='brier')
    rv=output.pivot(index='seed',columns='model',values='relative_mae')
    diffs=pd.DataFrame(index=pv.index)
    diffs['rich_minus_stage_rate_mae']=pv.rich_revenue-pv.stage_rate_revenue
    diffs['rich_minus_simple_mae']=pv.rich_revenue-pv.simple_revenue
    diffs['simple_minus_stage_rate_mae']=pv.simple_revenue-pv.stage_rate_revenue
    diffs['rich_minus_simple_brier']=bp.rich_revenue-bp.simple_revenue
    diffs['rich_minus_stage_rate_relative_mae']=rv.rich_revenue-rv.stage_rate_revenue
    diffs['simple_minus_stage_rate_relative_mae']=rv.simple_revenue-rv.stage_rate_revenue
    dist=[]
    rng=np.random.default_rng(20271121)
    for col in diffs:
        d=diffs[col].dropna()
        values=d.to_numpy(dtype=float)
        bootstrap_medians=np.median(rng.choice(values,size=(4000,len(values)),replace=True),axis=1)
        dist.append({'comparison':col,'n_seeds':len(d),'median':float(d.median()),
            'mean':float(d.mean()),'q25':float(d.quantile(.25)),
            'q75':float(d.quantile(.75)), 'fraction_negative':float((d<0).mean()),
            'median_bootstrap_ci_low':float(np.quantile(bootstrap_medians,.025)),
            'median_bootstrap_ci_high':float(np.quantile(bootstrap_medians,.975))})
    return {'n_requested':requested,'n_complete':len(pv),
            'first_seed':first_seed,'opportunities_per_seed':n_opportunities,
            'single_seed_oracle':False,
            'assessment':('Exploratory partial replication. Not final 20-seed evidence.'
                          if len(pv)<20 else 'Completed 20+ independent full-scale seeds.'),
            'results_on':'synthetic data','comparisons':dist}


def run(root:str|Path='.', *,seeds:int=20, opportunities:int=10000,
        first_seed:int=43001)->dict:
    if seeds<1 or opportunities<1000:raise ValueError('invalid replication size')
    root=Path(root).resolve()
    cfg=yaml.safe_load((root/'config'/'scale20k.yaml').read_text())
    base=json.loads((root/'results'/'mvp_summary.json').read_text())
    sc=float(base['baseline_5_C']);rc=float(base['candidate_C'])
    dest=root/'results'/'fullscale_replication'/f'{opportunities}_deals';dest.mkdir(parents=True,exist_ok=True)
    manifest_path=dest/'config_manifest.json'
    record={'opportunities_per_seed':opportunities,'first_seed':first_seed,
            'horizon_days':60,'simple_C':sc,'rich_C':rc,'stage_rates_fit_on_train_validation':True,
            'cfg_without_seed':{k:v for k,v in cfg.items() if k!='seed'}}
    if manifest_path.exists() and json.loads(manifest_path.read_text())!=record:
        raise ValueError('Existing replication folder has a different configuration')
    manifest_path.write_text(json.dumps(record,indent=2))
    for i in range(seeds):
        seed=first_seed+i; file=dest/f'seed_{seed}.json'
        if file.exists():
            print(f'Seed {seed} already completed; reusing validated record',flush=True)
            continue
        st=time.monotonic()
        print(f'Seed {seed}: generating and evaluating {opportunities} synthetic deals',flush=True)
        records=_one(cfg,seed,opportunities,sc,rc,60,stage_rates_fit_on_tv=True)
        for r in records:
            r['seed']=int(seed)
        temp=dest/f'seed_{seed}.json.tmp'
        temp.write_text(json.dumps(records,indent=2));temp.replace(file)
        print(f'Seed {seed} finished in {time.monotonic()-st:.1f}s',flush=True)
    loaded=[]
    for i in range(seeds):
        file=dest/f'seed_{first_seed+i}.json'
        if file.exists():loaded.extend(json.loads(file.read_text()))
    output=pd.DataFrame(loaded)
    if len(output):
        output.to_csv(dest/'per_seed_model_metrics.csv',index=False)
        summary=summarize(output,opportunities,first_seed,seeds)
        pd.DataFrame(summary['comparisons']).to_csv(dest/'distribution.csv',index=False)
        (dest/'summary.json').write_text(json.dumps(summary,indent=2))
        return summary
    raise RuntimeError('No seed completed')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',default='.')
    p.add_argument('--seeds',type=int,default=20)
    p.add_argument('--opportunities',type=int,default=10000)
    p.add_argument('--first-seed',type=int,default=43001)
    a=p.parse_args()
    print(json.dumps(run(a.root,seeds=a.seeds,opportunities=a.opportunities,
                         first_seed=a.first_seed),indent=2))
