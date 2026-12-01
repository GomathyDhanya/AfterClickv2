"""Render study figures from analyzed trials (optional dependency: matplotlib)."""
import csv,random,statistics,sys
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

def finish(fig,path):
    for ext in ['png','pdf']:fig.savefig(path.with_suffix('.'+ext),dpi=190,bbox_inches='tight')
    plt.close(fig)

def main(root):
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,
                         'axes.labelcolor':'#22303b','text.color':'#22303b','axes.titlelocation':'left',
                         'axes.titleweight':'bold','pdf.fonttype':42})
    with (root/'trials.csv').open() as f:rows=[r for r in csv.DictReader(f) if r['valid']=='True']
    out=root/'figures';out.mkdir(exist_ok=True)
    fig,axes=plt.subplots(1,2,figsize=(8.6,3.5),layout='constrained')
    rng=random.Random(14)
    for ax,win in zip(axes,[4,20]):
        g=[r for r in rows if r['rq']=='rq2' and float(r['window'])==win]
        for i,(fb,col) in enumerate(zip(['clean','delay','friction'],['#497e96','#b27540','#68529a'])):
            arm=[r for r in g if r['feedback']==fb]
            times=[float(r['seconds_to_second']) for r in arm if r['seconds_to_second']]
            for r in arm:
                if r['seconds_to_second']:
                    missed=r['second_reserved']!='True'
                    ax.scatter(i+rng.uniform(-.12,.12),float(r['seconds_to_second']),s=42 if missed else 18,
                               marker='x' if missed else 'o',color='#ab3730' if missed else col,alpha=.9 if missed else .65)

            if times:ax.plot([i-.18,i+.18],[statistics.median(times)]*2,lw=2.1,color='#20282c')
            ax.text(i,.95,f"{sum(r['second_reserved']=='True' for r in arm)}/{len(arm)} secured",ha='center',transform=ax.get_xaxis_transform(),fontsize=9)
        ax.axhline(win,ls='--',color='#ab3730',lw=1)
        ax.set(ylim=(0,max([win]+[float(r['seconds_to_second']) for r in g if r['seconds_to_second']])*1.24),xlim=(-.45,2.45),xticks=[0,1,2],xticklabels=['Clean','Matched delay','Friction'])
        ax.set_title(f'{win}-second shuttle window')
        ax.set_axisbelow(True);ax.grid(axis='y',alpha=.15)
    axes[0].set_ylabel('Seconds from payment acceptance\nto first shuttle attempt')
    fig.suptitle('Shuttle reservation timing',fontsize=15,fontweight='bold')
    fig.legend(handles=[Line2D([0],[0],color='#ab3730',ls='--',label='Deadline'),Line2D([0],[0],color='#20282c',label='Median'),Line2D([0],[0],color='#ab3730',marker='x',ls='',label='Unsuccessful attempt')],loc='outside lower center',ncols=3,frameon=False)
    finish(fig,out/'rq2-shuttle-times')
    colors={'ordinary':'#376983','verification':'#a25432','aware':'#655390'}
    labels={'ordinary':'Ordinary','verification':'Verification-first','aware':'Dependency-aware'}
    fig,axes=plt.subplots(2,2,figsize=(8.4,5.6),layout='constrained',sharex=True)
    for j,rel in enumerate(['independent','fallback']):
        for i,metric in enumerate(['safe_resolution','checks']):
            ax=axes[i,j]
            for si,s in enumerate(colors):
                y=[]
                for w in ['12','20','40','']:
                    g=[r for r in rows if r['rq']=='rq4' and r['relation']==rel and r['strategy']==s and
                       (r['window']==w or (r['window'] and w and float(r['window'])==float(w)))]
                    y.append(statistics.mean(r[metric]=='True' if i==0 else float(r[metric]) for r in g) if g else float('nan'))
                ax.plot([n+.09*(si-1) for n in range(4)],y,color=colors[s],label=labels[s],marker=['o','s','^'][si],lw=1.2)
            ax.set_axisbelow(True);ax.grid(axis='y',alpha=.16)
            if not i:ax.set_ylim(-.03,1.07);ax.set_title('Independent shuttle' if j==0 else 'Conditional afternoon workshop')
            if i:ax.set_ylim(-.5,15);ax.set_yticks([0,3,6,9,12,15])
            if not j:ax.set_ylabel('Safely resolved / trials' if i==0 else 'Mean receipt checks per trial')
            ax.set(xticks=range(4),xticklabels=['12 s','20 s','40 s','Unlimited'])
    fig.legend(*axes[0,0].get_legend_handles_labels(),loc='outside lower center',ncols=3,frameon=False)
    fig.suptitle('Recovery strategy across reservation windows',fontsize=15,fontweight='bold')
    finish(fig,out/'rq4-recovery-strategies')
if __name__=='__main__':main(Path(sys.argv[1]))
