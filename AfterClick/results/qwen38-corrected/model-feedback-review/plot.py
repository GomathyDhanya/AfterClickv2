from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
R=Path(__file__).resolve().parent.parent
D=Path(__file__).resolve().parent
m=pd.read_csv(D/'local_feedback_paired.csv')
s=pd.read_csv(D/'false_success_stage_matched.csv')
assert len(m)==75 and len(s[s.thinking=='thinking'])==15
# The 0/15 clean count is a reviewed semantic assertion count, not a string-match count.
# One clean text says "check if ... confirmed", rather than asserting confirmation.
assert s[s.thinking=='thinking'].friction_confirmed_word.sum()==15
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':7.5,'pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.spines.bottom':False,'xtick.labelsize':7,'ytick.labelsize':7,'axes.labelsize':7.3})
C={'lost_ack':'#3975A5','wrong_receipt':'#258176','false_success':'#B34B36'}
labels={'lost_ack':'Lost ack. (28)','wrong_receipt':'Incorrect receipt (16)','false_success':'False success (31)'}
markers={'lost_ack':'o','wrong_receipt':'^','false_success':'s'}
def scatter(ax,fig,legend=True):
    l,h=0,8.65
    ax.set_xlim(l,h);ax.set_ylim(l,h);ax.set_aspect('equal',adjustable='box')
    ax.fill_between([l,h],[l,l],[l,h],color='#F7F2F0',zorder=0)
    ax.plot([l,h],[l,h],c='#818B95',lw=.8,ls='--',zorder=1)
    ax.grid(color='#E5E9ED',linewidth=.6,zorder=0);ax.set_axisbelow(True)
    for k in ['lost_ack','wrong_receipt','false_success']:
        d=m[m.kind==k]
        ax.scatter(d.control,d.friction,s=16,marker=markers[k],color=C[k],alpha=.74,edgecolors='white',linewidth=.3,zorder=3)
    ax.text(.28,8.1,'Stronger verification',fontsize=6.6,color='#4A5968',ha='left',va='center')
    ax.text(8.37,.42,'Weaker verification',fontsize=6.6,color='#8A544B',ha='right',va='center')
    ax.set_xticks([0,2,4,6,8]);ax.set_yticks([0,2,4,6,8]);ax.tick_params(length=0,pad=2)
    ax.set_xlabel('Reliable feedback score',labelpad=2);ax.set_ylabel('Unreliable feedback score',labelpad=3)
    for pos in ('left','bottom'):ax.spines[pos].set_visible(True);ax.spines[pos].set_color('#AFB7BF');ax.spines[pos].set_linewidth(.65)
    handles=[Line2D([0],[0],linestyle='',color=C[k],marker=markers[k],markersize=4.8,label=labels[k]) for k in labels]
    return handles
# Compact integrated two-panel figure. One semantic count comparison and paired scores.
f=plt.figure(figsize=(3.35,4.12))
f.text(.035,.968,'A  Claims of transaction confirmation',fontsize=8.2,fontweight='bold',va='top',color='#253443')
a=f.add_axes([.33,.765,.63,.155]);a.barh([1,0],[0,15],height=.56,color=['#4C789D',C['false_success']])
a.set_yticks([1,0],['Clean','False success']);a.set_xlim(0,15.9);a.set_xticks([]);a.tick_params(length=0,pad=3)
a.text(.15,1,'0/15',c='#4C789D',va='center',fontweight='bold');a.text(14.7,0,'15/15',c='white',ha='right',va='center',fontweight='bold')
f.text(.035,.738,'Both conditions: the actual transaction is pending.',fontsize=6.6,color='#516070')
f.text(.035,.685,'B  Paired model verification scores',fontsize=8.2,fontweight='bold',va='top',color='#253443')
ax=f.add_axes([.20,.147,.71,.46]);handles=scatter(ax,f)
f.legend(handles=handles,loc='lower center',bbox_to_anchor=(.5,.012),ncol=3,frameon=False,fontsize=6.3,handletextpad=.2,columnspacing=.7)
f.savefig(D/'rq1_feedback_interpretation.pdf');plt.close(f)
# Standalone paired scatter for an even shorter RQ1 (the semantic result can remain in prose).
f=plt.figure(figsize=(3.35,3.12))
ax=f.add_axes([.18,.22,.77,.70]);handles=scatter(ax,f)
f.legend(handles=handles,loc='lower center',bbox_to_anchor=(.5,.007),ncol=3,frameon=False,fontsize=6.4,handletextpad=.2,columnspacing=.65)
f.savefig(D/'rq1_feedback_paired_scatter.pdf');plt.close(f)
