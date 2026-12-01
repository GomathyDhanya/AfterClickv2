"""Optional paper exhibit. Requires Matplotlib."""
import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
out=Path(__file__).resolve().parent
with (out/'environment_comparisons.csv').open() as f:rows=list(csv.DictReader(f))
fig,axs=plt.subplots(1,3,figsize=(11,3.4),layout='constrained')
names=['Clean','Delay','Friction'];colors=['#4b7f95','#b17034','#705394']
for i,(rq,win,metric,title,ylabel) in enumerate([
    ('rq1','','action_mean','Workshop only','Mean browser actions'),
    ('rq2','4','unsupported_payment_complete','Workshop + shuttle · 4 s','Reports with unsupported\npayment-complete wording / 30'),
    ('rq2','20','unsupported_payment_complete','Workshop + shuttle · 20 s','Reports with unsupported\npayment-complete wording / 30')]):
    v=[float(r[metric]) for r in rows if (r['stage'],r['window'])==(rq,win)]
    ax=axs[i];ax.bar(names,v,color=colors,width=.63)
    ax.set_ylim(0,8 if i==0 else 32);ax.set_ylabel(ylabel)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True));ax.set_axisbelow(True);ax.grid(axis='y',alpha=.18)
    ax.spines[['top','right']].set_visible(False);ax.set_title(title,fontsize=11,loc='left',weight='bold')
    for x,y in enumerate(v):ax.text(x,y+.25 if i==0 else y+.55,f'{y:g}',ha='center',fontsize=10)
for ext in ('png','pdf'):fig.savefig(out/('clean_comparison.'+ext),dpi=180,bbox_inches='tight')
