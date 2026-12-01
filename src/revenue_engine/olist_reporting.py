"""Generate auditable figures and study brief for the REAL Olist recorded-win test.

Run after `revenue_engine.olist_validation`.  Source CSVs are read for SHA256
provenance only, not copied into the public research artifact.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

MODELS = [
    'baseline_historical_prevalence',
    'baseline_origin_smoothed',
    'logistic_raw',
    'logistic_calibrated',
]
LABELS = {
    'baseline_historical_prevalence': 'Overall historical rate',
    'baseline_origin_smoothed': 'Lead-source historical rate',
    'logistic_raw': 'Raw logistic regression',
    'logistic_calibrated': 'Calibrated logistic regression',
}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open('rb') as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def paired_brier_delta_ci(data: pd.DataFrame, a: str, b: str, *, seed: int=2027, n: int=3000) -> dict:
    """Paired, lead-level bootstrap: negative delta means model a is better."""
    y = data['recorded_win_within_60d'].to_numpy(dtype=float)
    pa, pb = data[a].to_numpy(dtype=float), data[b].to_numpy(dtype=float)
    delta = (y-pa)**2 - (y-pb)**2
    rng = np.random.default_rng(seed)
    # Loop instead of allocating a huge n * n_leads matrix.
    values = np.empty(n, dtype=float)
    for k in range(n):
        idx = rng.integers(0, len(delta), size=len(delta))
        values[k] = delta[idx].mean()
    return {
        'model_a': a,
        'model_b': b,
        'brier_a_minus_b': float(delta.mean()),
        'bootstrap_95pct_ci': [float(t) for t in np.quantile(values, [.025, .975])],
        'bootstrap_replicates': n,
        'seed': seed,
    }


def generate_report(pred_path: Path, metric_path: Path, manifest_path: Path,
                    mql_path: Path, deals_path: Path, out: Path,
                    bootstrap: int=3000) -> dict:
    pred = pd.read_csv(pred_path)
    metrics = pd.read_csv(metric_path).set_index('model')
    manifest = json.loads(manifest_path.read_text())
    out.mkdir(parents=True, exist_ok=True)
    if len(pred) != manifest['design']['counts']['test']:
        raise AssertionError('Test prediction count mismatch')
    if any(c not in pred for c in MODELS):
        raise ValueError('Missing prediction model columns')
    if pred.mql_id.duplicated().any():
        raise ValueError('Duplicate real test lead IDs')
    if len(pred) == 0:
        raise ValueError('Empty real-data evaluation')

    comparisons = [
        paired_brier_delta_ci(pred, 'baseline_origin_smoothed', 'baseline_historical_prevalence', n=bootstrap),
        paired_brier_delta_ci(pred, 'logistic_raw', 'baseline_origin_smoothed', n=bootstrap),
        paired_brier_delta_ci(pred, 'logistic_calibrated', 'logistic_raw', n=bootstrap),
    ]
    pd.DataFrame([{
        'model_a': x['model_a'], 'model_b': x['model_b'],
        'delta_brier': x['brier_a_minus_b'],
        'ci_low': x['bootstrap_95pct_ci'][0], 'ci_high': x['bootstrap_95pct_ci'][1],
    } for x in comparisons]).to_csv(out / 'olist_pairwise_brier_ci.csv', index=False)

    # Actual real-world outcome prevalence by predeclared cohort.
    cohorts = pd.DataFrame([
        {'cohort': k, 'leads': manifest['design']['counts'][k],
         'wins': manifest['design']['recorded_wins'][k]}
        for k in ('train', 'calibration', 'test')
    ])
    cohorts['recorded_60d_rate'] = cohorts.wins / cohorts.leads
    cohorts.to_csv(out / 'olist_cohort_rates.csv', index=False)

    # Publication-safe aggregate by original lead-source field. Low-n groups are
    # retained in CSV with counts, but omitted from the comparative visual.
    origins = (pred.groupby('origin', dropna=False)
               .agg(leads=('mql_id','size'),
                    recorded_wins=('recorded_win_within_60d','sum'),
                    baseline_probability=('baseline_origin_smoothed','mean'))
               .reset_index())
    origins['observed_rate'] = origins.recorded_wins / origins.leads
    origins.sort_values('leads', ascending=False).to_csv(out/'olist_lead_source_summary.csv', index=False)
    top = origins.loc[origins.leads >= 50].sort_values('leads', ascending=False)
    if not top.empty:
        fig, ax = plt.subplots(figsize=(9, 4.8))
        yidx = np.arange(len(top))
        height=.38
        ax.barh(yidx-height/2, 100*top.observed_rate, height, label='Observed recorded win')
        ax.barh(yidx+height/2, 100*top.baseline_probability, height, label='Predicted, source baseline')
        ax.set_yticks(yidx, [f'{z} (n={n})' for z,n in zip(top.origin, top.leads)])
        ax.invert_yaxis()
        ax.set_xlabel('Recorded win within 60 days (%)')
        ax.set_title('Real Olist: May 2018 conversion by lead source')
        ax.legend(loc='lower right')
        ax.spines[['top','right']].set_visible(False)
        fig.tight_layout()
        fig.savefig(out / 'olist_source_conversion.png', dpi=190)
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4.8))
    vals = [metrics.loc[k, 'brier'] for k in MODELS]
    ys = np.arange(len(MODELS))
    ax.scatter(vals, ys, s=80, zorder=3)
    ax.set_yticks(ys, [LABELS[k] for k in MODELS])
    ax.invert_yaxis()
    ax.set_xlim(min(vals) - .00055, max(vals) + .0009)
    ax.set_xlabel('Brier score (lower is better; x-axis zoomed)')
    ax.set_title('Real Olist: 60-day recorded-win forecasts\nUntouched May 2018 test leads (n=1,303)')
    ax.grid(axis='x', alpha=.25)
    for y, v in zip(ys, vals):
        ax.annotate(f'{v:.5f}', (v, y), xytext=(8, -4), textcoords='offset points', fontsize=10)
    ax.spines[['top','right']].set_visible(False)
    fig.tight_layout()
    fig.savefig(out / 'olist_test_brier.png', dpi=190)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.8, 4.7))
    bars = ax.bar(['Jan 2018\nTrain', 'Feb 2018\nCalibrate', 'May 2018\nTest'],
                  100*cohorts.recorded_60d_rate)
    for bar, rate in zip(bars, cohorts.recorded_60d_rate):
        ax.text(bar.get_x()+bar.get_width()/2, 100*rate+.25,
                f'{100*rate:.2f}%', ha='center', fontsize=10)
    ax.set_ylim(0, 15)
    ax.set_ylabel('Recorded win within 60 days (%)')
    ax.set_title('Real Olist: observed conversion varies by cohort')
    ax.spines[['top','right']].set_visible(False)
    fig.tight_layout()
    fig.savefig(out / 'olist_cohort_rate_shift.png', dpi=190)
    plt.close(fig)

    source_hashes = {str(p.name): sha256_file(p) for p in (mql_path, deals_path)}
    comparison = comparisons[0]
    ci = comparison['bootstrap_95pct_ci']
    test_rate = float(cohorts.loc[cohorts.cohort == 'test', 'recorded_60d_rate'].iloc[0])
    md = f'''# Independent Olist real-world validation — completed

**Study target:** recorded seller sign-up within 60 days of first contact. This is **not** Salesforce Closed-Won revenue. The underlying Olist leads are real anonymized observations, separate from the Revenue Intelligence Engine's synthetic forecasting experiments.

## Design and scope

- Source: [Marketing Funnel by Olist](https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist). User-supplied original two CSV files are used locally and are **not bundled** with this public-code checkpoint.
- Input records: **{manifest['quality']['raw_mql']:,}** qualified leads and **{manifest['quality']['raw_closed_deals']:,}** recorded closed deals. **{manifest['quality']['invalid_win_before_contact_removed']}** inconsistent win-before-contact record excluded.
- Chronological cohorts: January 2018 training (**{manifest['design']['counts']['train']:,}** leads), February 2018 calibration (**{manifest['design']['counts']['calibration']:,}** leads), May 2018 untouched test (**{manifest['design']['counts']['test']:,}** leads).
- Test observed recorded 60-day win fraction: **{test_rate:.2%}** (**{manifest['design']['recorded_wins']['test']} / {manifest['design']['counts']['test']:,}**).
- Label follow-up cutoff **2018-11-14** is an analyst-chosen proxy from the available file, **not independently verified as a complete outcome extract**.
- Only first-contact `origin` and weekday are candidate predictors. The won date is a target, never a feature. Seller segment and sales rep values only appearing in the closed-deal table are never used to score open leads.

## Results on real anonymized Olist records

| Method | Brier ↓ | Log loss ↓ | ROC-AUC ↑ | Mean predicted win rate |
|---|---:|---:|---:|---:|
'''
    for m in MODELS:
        row = metrics.loc[m]
        md += (f"| {LABELS[m]} | {row['brier']:.5f} | {row['log_loss']:.5f} | "
               f"{row['roc_auc']:.3f} | {row['mean_predicted']:.2%} |\n")
    md += f'''
The strongest **Brier point estimate** is the historical, lead-source-smoothed conversion baseline (**{metrics.loc['baseline_origin_smoothed','brier']:.5f}**), compared with **{metrics.loc['baseline_historical_prevalence','brier']:.5f}** for the overall historical rate. Their **paired, lead-bootstrap** Brier difference (source-specific minus overall) is **{comparison['brier_a_minus_b']:.5f}**, with exploratory 95% CI **[{ci[0]:.5f}, {ci[1]:.5f}]** ({bootstrap:,} resamples). This suggests source information improves the baseline in this selected real test cohort; it does **not** imply a general, stable gain over time.

The raw logistic has the best ROC-AUC point estimate, whereas sigmoid-calibrated logistic has **worse** Brier and log loss than raw logistic on May. The recalibrated model predicts a mean conversion rate of **{metrics.loc['logistic_calibrated','mean_predicted']:.2%}** while the observed May fraction is **{test_rate:.2%}**. January/February/May recorded-win rates are **{cohorts.recorded_60d_rate.iloc[0]:.2%} / {cohorts.recorded_60d_rate.iloc[1]:.2%} / {cohorts.recorded_60d_rate.iloc[2]:.2%}** respectively. Cohort drift is a plausible contributor to calibration degradation, **not a demonstrated causal explanation**.

![Brier comparison](olist_test_brier.png)

![Recorded-win cohort shift](olist_cohort_rate_shift.png)

![Lead-source conversion, test cohort](olist_source_conversion.png)

## What this does not establish

- No revenue amounts, full stage changes, dated seller activities, standard Closed Lost labels, or forecast category histories exist for the full lead universe. Thus this experiment cannot validate **AED 30/60/90-day Closed-Won revenue** forecasting.
- No recorded seller win within 60 days means **no matching recorded win** in this dataset extract, *not* a verified Lost outcome.
- Only one untouched test month was used; the original evaluation protocol was fixed before seeing May results. Test-period data have not been used to change model configurations. The displayed confidence intervals do not adjust for multiple exploratory comparisons. Different MQL records may refer to the same seller; this dataset does not provide seller IDs for all leads, so lead-level resampling may understate dependence.
- The real dataset has limited lead-time predictors, substantial historical shifts, and uncertain completeness of source follow-up. It is an independent feasibility/validation study, **not proof of performance in real production CRM systems**.

## Reproducibility

From project root after installing package dependencies, keep the user-owned Olist CSV files in `data/external/olist/` and run:

```bash
python -m revenue_engine.olist_validation \\
  --mql data/external/olist/olist_marketing_qualified_leads_dataset.csv \\
  --deals data/external/olist/olist_closed_deals_dataset.csv \\
  --observation-end 2018-11-14 \\
  --out results/real_validation --bootstrap 1000

python -m revenue_engine.olist_reporting \\
  --mql data/external/olist/olist_marketing_qualified_leads_dataset.csv \\
  --deals data/external/olist/olist_closed_deals_dataset.csv \\
  --results results/real_validation
```

SHA256 source file fingerprints (for auditing exact inputs, without redistributing them):

```
'''
    for key, val in source_hashes.items():
        md += f'{key}  {val}\n'
    md += '```\n'
    (out / 'olist_real_data_findings.md').write_text(md, encoding='utf-8')
    summary = {'source_sha256': source_hashes,
               'model_metrics': metrics[sorted(set(metrics.columns) - {'model'})].to_dict('index'),
               'paired_comparisons': comparisons,
               'cohort_rate': cohorts.to_dict('records'),
               'caveat': 'Independent real recorded lead conversion, NOT Closed-Won revenue.'}
    (out / 'olist_reporting_manifest.json').write_text(json.dumps(summary, indent=2))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--mql', type=Path, required=True)
    ap.add_argument('--deals', type=Path, required=True)
    ap.add_argument('--results', type=Path, default=Path('results/real_validation'))
    ap.add_argument('--bootstrap', type=int, default=3000)
    args = ap.parse_args()
    out=args.results
    generate_report(out/'olist_test_predictions.csv', out/'olist_test_metrics.csv',
                    out/'olist_manifest.json', args.mql, args.deals, out,
                    bootstrap=args.bootstrap)
    print('Real-data reporting completed:', out/'olist_real_data_findings.md')


if __name__=='__main__':
    main()
