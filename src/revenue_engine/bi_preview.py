"""Static preview of Power BI-bound synthetic weekly forecasting data."""
from pathlib import Path
import argparse
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--audit',type=Path,default=Path('powerbi/data/WeeklyModelAudit.csv'))
    p.add_argument('--out',type=Path,default=Path('figures/phase4_powerbi_data_preview.png'))
    a=p.parse_args()
    x=pd.read_csv(a.audit,parse_dates=['snapshot_date'])
    if x.duplicated(['snapshot_date','model_name']).any():
        raise ValueError('Duplicate model/date grain')
    normal=x.loc[x.model_name=='Historical stage rates'].sort_values('snapshot_date')
    rich=x.loc[x.model_name=='Rich CRM logistic'].sort_values('snapshot_date')
    fig, ax=plt.subplots(figsize=(11,4.5))
    ax.plot(normal.snapshot_date,normal.actual_aed/1e6,label='Realized 60-day revenue')
    ax.plot(normal.snapshot_date,normal.forecast_aed/1e6,label='Historical stage-rate forecast')
    ax.plot(rich.snapshot_date,rich.forecast_aed/1e6,label='Rich CRM logistic forecast')
    ax.set(xlabel='Weekly snapshot date',ylabel='Revenue (AED millions)',title='60-day won-revenue forecasts — synthetic CRM test era')
    ax.legend(frameon=False)
    ax.grid(alpha=.2)
    fig.autofmt_xdate()
    fig.tight_layout()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(a.out,dpi=160)
    plt.close(fig)
    print(a.out)

if __name__=='__main__':
    main()
