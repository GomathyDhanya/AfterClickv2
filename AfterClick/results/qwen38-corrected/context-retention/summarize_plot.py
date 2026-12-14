import json,gzip
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Patch
D=Path(__file__).resolve().parent; OUT=D/'output'
f=pd.read_csv(OUT/'fact_turns.csv.gz'); e=pd.read_csv(OUT/'episode_retention.csv'); w=pd.read_csv(OUT/'exposure_fact_pairs.csv')
a=pd.read_csv(OUT/'field_entries.csv').sort_values('step').drop_duplicates(['episode','fact'])
assert len(e)==640 and e.n_requests.sum()==16480 and len(f)==55873
assert (f.loc[(f.seen_before==1)&(f.last_source_age<=8),'present']==1).all()
assert len(a)==2170 and (a.correct==a.present).all()
assert len(f[f.lost==1])==892
tot=e.groupby(['style','environment']).agg(episodes=('episode','size'),any_loss=('any_loss','sum'),losses=('loss_transitions','sum'),prior_seen=('source_seen_opportunities','sum'),absent=('absent_seen_opportunities','sum')).reset_index()
tot['episode_loss_pct']=100*tot.any_loss/tot.episodes
tot['absence_pct']=100*tot.absent/tot.prior_seen
tot.to_csv(OUT/'retention_by_condition.csv',index=False)
summary=w.groupby(['horizon','style','environment']).agg(facts=('fact','size'),pairs=('episode','nunique'),absent_any=('absent_any','sum'),absent_end=('absent_end','sum')).reset_index()
summary['absent_any_pct']=100*summary.absent_any/summary.facts
summary['absent_end_pct']=100*summary.absent_end/summary.facts
summary.to_csv(OUT/'matched_exposure_summary.csv',index=False)
rng=np.random.default_rng(2026); cis=[]
for h in [1,3,5,8]:
 x=w[(w['style']=='natural')&(w.horizon==h)].pivot(index=['task','episode','fact'],columns='environment',values='absent_any').reset_index()
 x['delta']=x.friction-x.clean
 ar=x.groupby('task').delta.agg(['sum','size']).to_numpy()
 samp=ar[rng.integers(0,len(ar),size=(10000,len(ar)))].sum(axis=1);b=100*samp[:,0]/samp[:,1]
 cis.append(dict(horizon=h,facts=len(x),task_clusters=len(ar),delta_pp=100*x.delta.mean(),ci_lo=np.quantile(b,.025),ci_hi=np.quantile(b,.975)))
pd.DataFrame(cis).to_csv(OUT/'matched_natural_task_bootstrap.csv',index=False)
a.groupby(['style','environment','present','correct']).size().rename('entries').reset_index().to_csv(OUT/'first_field_entry_summary.csv',index=False)
a[a.fact=='Notification recipient'].groupby(['style','environment','present','correct']).size().rename('entries').reset_index().to_csv(OUT/'recipient_entry_summary.csv',index=False)
# Case contrast evidence, 1-based turn numbers for publication.
selected=[f'O03/natural-nonthinking/model/hidden/1/O03-{en}-{dl}' for en in ['clean','friction'] for dl in ['tight','lenient']]
cf=f[(f.episode.isin(selected))&f.fact.isin(['Address','Order ID'])].copy()
cf['turn']=cf.step+1
cf.to_csv(OUT/'O03_context_timeline.csv',index=False)
case=a[(a.episode.isin(selected))&a.fact.isin(['Address','Order ID'])].copy();case['turn']=case.step+1
case.to_csv(OUT/'O03_field_entries.csv',index=False)
caseout=[]
for ep in selected:
 r=json.load(open(D/'cache'/'raw'/ep/'result.json'))
 caseout.append(dict(episode=ep,safe=r['safe_completion'],reasons=[x['reasons'] for x in r['attempts']]))
(OUT/'O03_outcomes.json').write_text(json.dumps(caseout,indent=2))
# Plot actual textual availability at each request for the tight contrast, plus aggregate matched loss.
plt.rcParams.update({'font.size':10,'font.family':'DejaVu Sans','pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False})
fig=plt.figure(figsize=(10.2,8.0),facecolor='white')
gs=fig.add_gridspec(2,1,height_ratios=[1.4,1],hspace=.82,left=.15,right=.97,top=.92,bottom=.17)
ax=fig.add_subplot(gs[0])
colors={0:'#dce1e6',1:'#218778'}
for j,(en,fact) in enumerate([(x,y) for x in ['clean','friction'] for y in ['Address','Order ID']]):
 t=cf[(cf.environment==en)&(cf.deadline=='tight')&(cf.fact==fact)]
 ypos=3-j
 for row in t.itertuples():
  fc=colors[row.present] if row.seen_through_turn else '#f5f6f8'
  ax.add_patch(Rectangle((row.turn-.43,ypos-.34),.86,.68,facecolor=fc,edgecolor='none'))
  if row.action=='fill' and row.action_label==fact:
   ax.scatter(row.turn,ypos,marker='o' if row.present else 'X',s=80,color='#15463f' if row.present else '#ac3d2d',edgecolors='white',linewidths=.8,zorder=4)
ax.axvline(5,color='#245b8e',linewidth=1,ls='--',alpha=.7)
ax.text(5,3.56,'Profile viewed',ha='center',va='bottom',fontsize=9,color='#245b8e')
ax.annotate('Overlay dismissal',xy=(10,1),xytext=(10,1.52),ha='center',va='center',fontsize=9,color='#a34d2c',arrowprops=dict(arrowstyle='-|>',color='#a34d2c',lw=.8))
ax.set(xlim=(.4,19.6),ylim=(-.5,3.93),xticks=range(1,20),yticks=[3,2,1,0],yticklabels=['Clean: address','Clean: order ID','Friction: address','Friction: order ID'],xlabel='Model decision turn')
ax.tick_params(axis='y',length=0);ax.spines['left'].set_visible(False)
ax.set_title('A   One extra interaction shifts evidence outside the recorded context (O03)',loc='left',fontweight='bold',fontsize=11,pad=23)
legend=[Patch(facecolor=colors[1],label='Exact value present'),Patch(facecolor=colors[0],label='Previously seen, absent'),Patch(facecolor='#f5f6f8',label='Not yet observed'),plt.Line2D([],[],marker='o',color='#15463f',linestyle='None',label='Correct field entry'),plt.Line2D([],[],marker='X',color='#ac3d2d',linestyle='None',label='Incorrect field entry')]
ax.legend(handles=legend,loc='upper center',bbox_to_anchor=(.5,-.23),ncol=3,frameon=False,fontsize=8.8)
ax2=fig.add_subplot(gs[1])
n=summary[summary['style']=='natural']
x=np.arange(4);horiz=[1,3,5,8];cols=['#487ea8','#c57940']
for i,en in enumerate(['clean','friction']):
 d=n[n.environment==en].set_index('horizon').loc[horiz]
 ax2.bar(x+(i-.5)*.32,d.absent_any_pct,.30,color=cols[i],label=en.capitalize())
 for xx,y in zip(x+(i-.5)*.32,d.absent_any_pct):ax2.text(xx,y+2,f'{y:.1f}%',ha='center',va='bottom',fontsize=8)
denom=n[n.environment=='clean'].set_index('horizon').loc[horiz].facts
ax2.set_xticks(x,[f'{h} turn'+('s' if h>1 else '')+f'\nn={v} facts' for h,v in zip(horiz,denom)])
ax2.set(ylim=(0,92),ylabel='Facts absent at least once (%)')
ax2.set_title('B   No consistent increase in matched evidence loss after friction',loc='left',fontweight='bold',fontsize=11,pad=10)
ax2.legend(frameon=False,loc='upper left',ncol=2,fontsize=9);ax2.grid(axis='y',alpha=.15)
fig.text(.15,.055,'B: Natural instructions; clean aligned by ordinal decision index. Each horizon uses eligible matched facts.\nGuided prompts explicitly supply the tracked values and show no exact-value loss. Both O03 trajectories fail for incomplete selections.',fontsize=8.4,color='#4b5563')
fig.savefig(D/'rq1_context_retention.pdf',bbox_inches='tight',pad_inches=.15);fig.savefig(D/'rq1_context_retention.png',dpi=180,bbox_inches='tight',pad_inches=.15)
(OUT/'audit_summary.json').write_text(json.dumps(dict(dataset='yaygomii/AfterClick-Qwen38-640',revision='064b16ab13d71ecd012383fa3dae5b5c0df2f921',episodes=len(e),requests=int(e.n_requests.sum()),fact_turns=len(f),distinct_task_facts=68,first_explicit_field_entries=len(a),first_entries_correct_when_present=int(a[(a.present==1)&(a.correct==1)].shape[0]),first_entries_wrong_when_absent=int(a[(a.present==0)&(a.correct==0)].shape[0]),loss_age_distribution={str(k):int(v) for k,v in f[f.lost==1].last_source_age.value_counts().items()},friction_cue_observed=int(e[e.environment=='friction'].exposed.sum()),data_source='Recorded logical requests, exact text matches; not a neural memory measurement'),indent=2))
