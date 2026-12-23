"""Reproduce Phase 3 conditional simulation and full-scale independent seeds.

Requires an existing 20k Phase 2 core checkpoint. For a clean clone, first run:
    python research/run_phase2.py

This runner preserves all existing frozen and expanding forecast results.
"""
from __future__ import annotations
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from revenue_engine.simulate import run as simulate
from revenue_engine.conditional_oracle import run as conditional_oracle
from revenue_engine.fullscale_replication import run as fullscale


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--oracle-rows',type=int,default=1200)
    p.add_argument('--oracle-mc',type=int,default=256)
    p.add_argument('--oracle-dates',type=int,default=4)
    p.add_argument('--seeds',type=int,default=20)
    p.add_argument('--opportunities',type=int,default=10000)
    args=p.parse_args(); root=Path(__file__).resolve().parents[1]
    for name in ['mvp_snapshots_60d.csv','mvp_test_predictions_60d.csv','mvp_summary.json']:
        if not (root/'results'/name).exists():
            raise FileNotFoundError(f'Missing Phase 2 core: results/{name}; run python research/run_phase2.py first')
    journal=root/'data/bronze/oracle_state_history.csv'
    if not journal.exists():
        print('Regenerating byte-preserving 20k simulator data with an oracle-only journal',flush=True)
        simulate(root/'config/scale20k.yaml')
    oracle=conditional_oracle(root,opportunities=args.oracle_rows,
        mc=args.oracle_mc,snapshot_dates=args.oracle_dates)
    print(f'Conditional Monte Carlo sample complete: {oracle["sampled_rows"]} rows',flush=True)
    seed_summary=fullscale(root,seeds=args.seeds,opportunities=args.opportunities)
    print(f'Independent synthetic universes completed: {seed_summary["n_complete"]}',flush=True)
    print('All results are on synthetic data. A sampled conditional probability check is NOT a full revenue-MAE oracle.')

if __name__=='__main__':main()
