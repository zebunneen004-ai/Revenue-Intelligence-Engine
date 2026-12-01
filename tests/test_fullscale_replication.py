from revenue_engine.fullscale_replication import summarize
import pandas as pd


def test_fullscale_seed_summary_distinguishes_independent_seeds_and_brier():
    rec=[]
    for s in [2,3,4]:
        for m,mae,brier in [('stage_rate_revenue',1000+s,None),
                            ('simple_revenue',1050+s,.15),
                            ('rich_revenue',980+s,.14)]:
            rec.append({'seed':s,'model':m,'revenue_mae':mae,
                        'relative_mae':mae/10000,'brier':brier})
    out=summarize(pd.DataFrame(rec),10000,2,20)
    assert out['n_complete']==3
    assert out['n_requested']==20
    assert 'partial' in out['assessment'].lower()
    for row in out['comparisons']:
        assert row['n_seeds']==3
        assert row['median_bootstrap_ci_low']<=row['median']<=row['median_bootstrap_ci_high']
