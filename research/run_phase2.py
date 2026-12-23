"""Rebuild 20k stable-regime Revenue Intelligence checkpoint from clean clone.

Results are on synthetic data. The large-sample hidden-state branch is a
privileged learned proxy, NOT an exact simulation oracle.
"""
from __future__ import annotations
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))

from revenue_engine.simulate import run as simulate
from revenue_engine.qa import load_clean, validate
from revenue_engine.mvp import run as core
from revenue_engine.diagnostics import run as diagnostics
from revenue_engine.update_policy import run as update
from revenue_engine.update_uncertainty import run as uncertainty
from revenue_engine.frozen_stage_sensitivity import run as sensitivity
from revenue_engine.benchmarks import run as benchmark
from revenue_engine.seed_sweep import run as seed_sweep


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--reuse-core",action="store_true",help="Use existing 20k source results without regenerating")
    p.add_argument("--donor-seeds",type=int,default=20)
    p.add_argument("--donor-opportunities",type=int,default=2000)
    p.add_argument("--replication-seeds",type=int,default=20)
    p.add_argument("--replication-opportunities",type=int,default=2000)
    a=p.parse_args();root=Path(__file__).resolve().parents[1]
    cfg=root/"config"/"scale20k.yaml"
    if not a.reuse_core:
        simulate(cfg)
        issues=validate(load_clean(root))
        if issues:raise RuntimeError("Synthetic source failed QA: " + "; ".join(issues))
        core(cfg)
        diagnostics(root,60)
    else:
        for path in [root/"results"/"mvp_snapshots_60d.csv", root/"results"/"mvp_test_predictions_60d.csv"]:
            if not path.exists():raise FileNotFoundError("Cannot reuse absent core output: " + str(path))
    update(root,60,13,cfg)
    uncertainty(root)
    sensitivity(root)
    benchmark(root,n_donor_seeds=a.donor_seeds,donor_opportunities=a.donor_opportunities)
    seed_sweep(root,seed_count=a.replication_seeds,n_opportunities=a.replication_opportunities)
    print("Phase 2 complete: 60-day synthetic CRM comparisons, benchmarks, and seed checks written under results/.")
    print("Note: hidden-state proxy is not an oracle; small-seed checks are not full-scale replications.")

if __name__=="__main__":main()
