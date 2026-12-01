"""Produce a static design preview from the Power BI QA audit; not a PBIX screenshot."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
A = pd.read_csv(ROOT/'powerbi/data/WeeklyModelAudit.csv',parse_dates=['snapshot_date'])
model = A.loc[A.model_name=='Rich CRM logistic'].sort_values('snapshot_date')
last = model.iloc[-1]
metrics=[]
for name,g in A.groupby('model_name'):
    metrics.append((name,g.absolute_error_aed.mean()))
metrics=sorted(metrics,key=lambda x:x[1])

fig=plt.figure(figsize=(16,9),facecolor='#F4F7FB')
ax=fig.add_axes([0,0,1,1]);ax.set_xlim(0,1);ax.set_ylim(0,1);ax.axis('off')
ax.add_patch(patches.Rectangle((0,0),.215,1,color='#102B42'))
ax.text(.035,.95,'R',color='white',fontsize=22,fontweight='bold',bbox={'boxstyle':'round,pad=.3','fc':'#087E87','ec':'none'})
ax.text(.075,.948,'REVENUE\nINTELLIGENCE',color='white',fontsize=14,fontweight='bold',va='center')
for i,(txt,now) in enumerate([('01    Executive overview',1),('02    Forecast accuracy',0),('03    Pipeline intelligence',0),('04    Real-world validation',0)]):
    y=.83-i*.075
    if now:ax.add_patch(patches.FancyBboxPatch((.017,y-.027),.183,.057,boxstyle='round,pad=.002,rounding_size=.012',fc='#1E455D',ec='none'))
    ax.text(.031,y,txt,color='#ffffff' if now else '#aec8d5',fontsize=11,va='center',fontweight='semibold' if now else 'normal')
ax.text(.024,.18,'SYNTHETIC AED REVENUE',color='#c8d7df',fontsize=10,fontweight='bold')
ax.text(.024,.145,'Real Olist conversion results\nlive on a separate report page.',color='#aec8d5',fontsize=9)
ax.text(.257,.934,'Executive revenue overview',color='#102B42',fontsize=23,fontweight='bold')
ax.text(.257,.897,'60-day won revenue   •   20,000-opportunity synthetic universe   •   frozen test',color='#627586',fontsize=10)
ax.add_patch(patches.FancyBboxPatch((.815,.914),.155,.035,boxstyle='round,pad=.002,rounding_size=.015',fc='white',ec='#d3e0e9'))
ax.text(.893,.931,'SYNTHETIC  •  QA PREVIEW',ha='center',va='center',fontsize=8,color='#087E87',fontweight='bold')

labels=['Forecast for last week','Actual future wins','Signed forecast bias','Open pipeline value']
vals=[last.forecast_aed,last.actual_aed,last.bias_aed,last.open_pipeline_aed]
subs=['Selected snapshot','Realized next 60 days','Forecast minus actual','Open deal values']
for i in range(4):
    x=.257+i*.181
    ax.add_patch(patches.FancyBboxPatch((x,.722),.171,.143,boxstyle='round,pad=.003,rounding_size=.013',fc='white',ec='#e3ebf3'))
    ax.text(x+.013,.829,labels[i].upper(),fontsize=8,color='#657b8e',fontweight='bold')
    ax.text(x+.013,.781,f'AED {vals[i]/1e6:,.2f}M',fontsize=20,fontweight='bold',color='#102B42')
    ax.text(x+.013,.743,subs[i],fontsize=9,color='#738698')

ax.add_patch(patches.FancyBboxPatch((.257,.255),.439,.445,boxstyle='round,pad=.003,rounding_size=.012',fc='white',ec='#e3ebf3'))
ax.add_patch(patches.FancyBboxPatch((.713,.255),.264,.445,boxstyle='round,pad=.003,rounding_size=.012',fc='white',ec='#e3ebf3'))
ax.text(.275,.661,'Forecast vs realized won revenue',fontsize=12,color='#102B42',fontweight='bold')
ax.text(.275,.635,'Weekly snapshots; overlapping future 60-day windows',fontsize=9,color='#74899a')
ax.text(.731,.661,'Forecast accuracy comparison',fontsize=12,color='#102B42',fontweight='bold')
ax.text(.731,.635,'Average revenue MAE, lower is better',fontsize=9,color='#74899a')
line=fig.add_axes([.286,.31,.387,.28],facecolor='white')
line.plot(model.snapshot_date,model.actual_aed/1e6,color='#102B42',lw=2.2,label='Realized')
line.plot(model.snapshot_date,model.forecast_aed/1e6,color='#087E87',lw=2.2,label='Rich CRM logistic')
line.set_ylabel('AED million',fontsize=9,color='#52697a');line.tick_params(axis='x',labelrotation=20,labelsize=8,colors='#61788b');line.tick_params(axis='y',labelsize=8,colors='#61788b');line.grid(axis='y',alpha=.14);line.spines[['top','right','left']].set_visible(False);line.legend(loc='upper center',bbox_to_anchor=(.5,1.17),ncol=2,frameon=False,fontsize=8)
bar=fig.add_axes([.755,.312,.196,.28],facecolor='white')
sel=[m for m in metrics if m[0]!='Raw in-window pipeline']
sel=sel[::-1]
bar.barh([x[0] for x in sel],[x[1]/1e6 for x in sel],color=['#087E87' if x[0]=='Rich CRM logistic' else '#3169CB' for x in sel],height=.65)
bar.set_xlabel('MAE, AED million',fontsize=8,color='#52697a');bar.tick_params(axis='y',labelsize=8,colors='#536b7d');bar.tick_params(axis='x',labelsize=8,colors='#61788b');bar.grid(axis='x',alpha=.13);bar.set_axisbelow(True);bar.spines[['top','right','left']].set_visible(False)
ax.add_patch(patches.FancyBboxPatch((.257,.105),.72,.13,boxstyle='round,pad=.003,rounding_size=.012',fc='white',ec='#e3ebf3'))
ax.text(.275,.2,'How to interpret this',fontsize=12,color='#102B42',fontweight='bold')
ax.text(.275,.168,'Historical stage rates have the lowest point-estimate 60-day revenue MAE in this test universe.',fontsize=10,color='#5e7082')
ax.text(.275,.143,'Model rankings are descriptive here: independent-seed tests do not establish a secure revenue advantage.',fontsize=10,color='#5e7082')
ax.text(.257,.048,'STATIC DESIGN PREVIEW  •  Generated from Phase 5 CSV exports; not a Power BI Desktop screenshot.',fontsize=9,color='#6f8093')
out=ROOT/'powerbi/phase6_executive_static_preview.png'
fig.savefig(out,dpi=150,facecolor=fig.get_facecolor())
print(out, out.stat().st_size)
