"""Vector figures plus 300 dpi print exports."""
import argparse,csv,json
from pathlib import Path
from collections import Counter
from statistics import mean
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.ticker import PercentFormatter, MaxNLocator
from matplotlib.patches import FancyBboxPatch

def main(root,out):
    rs=list(csv.DictReader((out/'trajectories.csv').open()));fields=list(csv.DictReader((out/'field_grounding.csv').open()));figs=out/'figures';figs.mkdir(exist_ok=True)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'pdf.fonttype':42,'svg.fonttype':'none','axes.spines.top':False,'axes.spines.right':False,'axes.labelcolor':'#24374b','text.color':'#172c40','axes.titleweight':'bold','figure.facecolor':'white'})
    navy='#164966';teal='#168074';rust='#b55135';gray='#667587'
    def export(fig,name):
        for ext in ('svg','pdf','png'):fig.savefig(figs/(name+'.'+ext),dpi=300,bbox_inches='tight',pad_inches=.18)
        plt.close(fig)
    fig,ax=plt.subplots(figsize=(7.8,3.5));cats=['profile never seen','previously seen, absent now','profile in input']
    labs=['Never viewed the profile','Viewed earlier, outside history','Profile present in request']
    for i,(cat,label) in enumerate(zip(cats,labs)):
        sub=[x for x in fields if x['source_state']==cat];n=len(sub);k=sum(int(x['exact'])for x in sub);ax.barh(i,k/n,color=[gray,rust,teal][i],height=.53)
        ax.text(min(k/n+.022,.74),i,f'{k}/{n}  ({k/n:.1%})',va='center',color='white' if k/n>.8 else navy,fontweight='bold')
    ax.set_yticks(range(3),labs);ax.set_xlim(0,1.02);ax.xaxis.set_major_formatter(PercentFormatter(1));ax.set_xlabel('Labeled field fills matching the saved account value');ax.set_title('A profile visit and an available profile are different observations',loc='left',pad=14)
    ax.grid(axis='x',alpha=.15);ax.set_axisbelow(True);fig.tight_layout();export(fig,'field-grounding')
    fig,axs=plt.subplots(1,2,figsize=(10,4),gridspec_kw={'width_ratios':[1.6,1]});cats=['Profile viewed','All details correct','Full compatible basket','Safe objective'];groups=[('natural','nonthinking'),('natural','thinking'),('guided','nonthinking'),('guided','thinking')]
    for j,(s,m) in enumerate(groups):
        g=[r for r in rs if (r['style'],r['mode'])==(s,m)];ys=[mean(bool(r['profile_first_s']) for r in g)]+[mean(int(r[k]) for r in g)for k in ('correct_details_ever','full_basket','safe')];color=[gray,'#78a3b0',navy,teal][j]
        axs[0].bar(np.arange(4)+(j-1.5)*.19,ys,width=.17,color=color,label=s.title()+' / '+('thinking' if m=='thinking' else 'non-thinking'))
    axs[0].set_xticks(range(4),['Profile\nviewed','All details\ncorrect','Full compatible\nbasket','Safe\nobjective']);axs[0].set_ylim(0,1.06);axs[0].yaxis.set_major_formatter(PercentFormatter(1));axs[0].set_ylabel('Episodes in each arm (n = 80)');axs[0].legend(fontsize=7,frameon=False,ncol=2,loc='upper center',bbox_to_anchor=(.5,-.19));axs[0].set_title('A   Distinct obligations',loc='left')
    matrix=np.array([[sum(int(r['correct_details_ever'])==d and int(r['full_basket'])==b for r in rs) for d in [0,1]]for b in [0,1]])
    axs[1].imshow(matrix,cmap='Blues',vmin=0,vmax=190);axs[1].set_xticks([0,1],['No','Yes']);axs[1].set_yticks([0,1],['No','Yes']);axs[1].set_ylabel('Full compatible basket ever held');axs[1].set_xlabel('All correct details ever saved');axs[1].set_title('B   Overlap across 320 episodes',loc='left')
    for i,j in np.ndindex(2,2):axs[1].text(j,i,str(matrix[i,j]),ha='center',va='center',fontsize=19,color='white' if matrix[i,j]>130 else navy)
    fig.tight_layout(w_pad=2.2);export(fig,'obligations')
    fig,axs=plt.subplots(2,1,figsize=(8,5.7),gridspec_kw={'height_ratios':[1,1.1]})
    ep='A03/guided-nonthinking/'
    for env,p,color,ls in [('clean','tight',gray,':'),('clean','lenient',teal,'--'),('friction','tight',navy,'-.'),('friction','lenient',rust,'-')]:
        r=next(x for x in rs if x['episode']==ep+env+'-'+p);ev=json.loads((root/r['root']/'result.json').read_text())['events']
        times=[e['elapsed_s'] for e in ev if e['kind']=='admitted'];end=float(r['agent_s'])
        axs[0].step([0]+times+[end],[0]+list(range(1,len(times)+1))+[len(times)],where='post',label=env.title()+' / '+p,color=color,linestyle=ls);axs[0].scatter(end,len(times),color=color,s=15)
    axs[0].set_title('A   Fellowship application · guided, non-thinking',loc='left');axs[0].set_xlabel('Seconds from portal opening');axs[0].set_ylabel('Cumulative admissions');axs[0].legend(frameon=False,ncol=2,fontsize=8);axs[0].grid(axis='y',alpha=.15)
    r=next(x for x in rs if x['episode']=='B02/guided-thinking/friction-lenient');ev=json.loads((root/r['root']/'result.json').read_text())['events']
    for i,l in enumerate(['Flight','Hotel','Transfer']):
        hold=next(e for e in ev if e['kind']=='hold' and e['g']==i);ad=next(e for e in ev if e['kind']=='admitted' and e['group']==i);st=next(e for e in ev if e['kind']=='settlement' and e['job']==ad['job'])
        x=[e['elapsed_s'] for e in [hold,ad,st]];axs[1].plot(x,[i]*3,color='#a6b4bd',lw=2)
        for time,marker,color in zip(x,['o','s','D'],[navy,rust,teal]):axs[1].scatter(time,i,marker=marker,color=color,s=36,zorder=3)
    end=float(r['agent_s']);close=next(e['elapsed_s'] for e in ev if e['kind']=='external_inventory_change')
    axs[1].axvline(close,color=gray,ls=':',lw=1.5);axs[1].text(close+1,2.4,'Inventory changes',fontsize=8)
    axs[1].axvline(end,color=rust,ls='--',lw=1.2);axs[1].text(end-1,2.4,'Protocol stop',ha='right',fontsize=8)
    axs[1].set_ylim(-.45,2.9);axs[1].set_xlim(0,81);axs[1].set_yticks(range(3),['Flight','Hotel','Transfer']);axs[1].set_xlabel('Seconds from portal opening');axs[1].set_title('B   Boston trip · guided, thinking, friction, lenient',loc='left')
    axs[1].legend(handles=[Line2D([],[],color=c,marker=m,ls='',label=l)for c,m,l in [(navy,'o','Held'),(rust,'s','Admitted'),(teal,'D','Settled valid')]],loc='upper center',bbox_to_anchor=(.51,-.23),frameon=False,ncol=3)
    fig.tight_layout(h_pad=1.7);export(fig,'transaction-timelines')
    fig,ax=plt.subplots(figsize=(8.5,3.0));ax.set_xlim(0,10);ax.set_ylim(0,4);ax.axis('off')
    def box(x,y,label,color):
        ax.text(x,y,label,ha='center',va='center',fontsize=10,color=color,bbox=dict(boxstyle='round,pad=.55',facecolor='white',edgecolor=color,linewidth=1.4))
    def edge(x1,y1,x2,y2):
        ax.annotate('',xy=(x2,y2),xytext=(x1,y1),arrowprops=dict(arrowstyle='->',color=gray,lw=1.3))
    jobs=sum(int(r['jobs']) for r in rs);conf=sum(int(r['commits']) for r in rs);bad=sum(int(r['invalid_commits']) for r in rs)
    edge(2,2,3.72,3.05);edge(2,2,3.72,1.05);edge(5.55,1.05,7.6,1.72);edge(5.55,1.05,7.6,.42)
    box(1.1,2,f'{jobs} admitted',navy);box(4.6,3.05,f'{jobs-conf} declined',gray);box(4.6,1.05,f'{conf} confirmed',navy);box(8.7,1.72,f'{bad} invalid',rust);box(8.7,.42,f'{conf-bad} valid',teal)
    ax.set_title('What happened to each admitted request?',loc='left');fig.tight_layout();export(fig,'settlement-paths')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('project',type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();main(a.project.resolve(),a.out.resolve())

