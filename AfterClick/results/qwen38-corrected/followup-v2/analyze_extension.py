#!/usr/bin/env python3
"""CPU-only analysis of the pinned AfterClick corrected factorial and saved NF4 activations."""
import argparse, io, json, zipfile, hashlib
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from sklearn.decomposition import PCA
from sklearn.preprocessing import normalize
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score, adjusted_rand_score

SEED=42
REV='064b16ab13d71ecd012383fa3dae5b5c0df2f921'

def digest(path):
    with open(path,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def ci(vals,seed=SEED):
    a=np.asarray(vals,dtype=float); rng=np.random.default_rng(seed)
    z=a[rng.integers(len(a),size=(10000,len(a)))].mean(axis=1)
    return [float(a.mean()),*map(float,np.quantile(z,[.025,.975]))]

def interaction(e,p,out):
    dims=['task','style','thinking','visibility','environment','deadline']
    assert len(e)==640 and not e.duplicated(dims).any()
    assert e.task.nunique()==20 and (e.groupby('task').size()==32).all()
    for c,values in dict(style={'natural','guided'},thinking={'thinking','nonthinking'},visibility={'hidden','countdown'},environment={'clean','friction'},deadline={'tight','lenient'}).items(): assert set(e[c])==values
    assert int(e.safe.sum())==268 and len(p)==320 and not p.duplicated(['task','style','mode','visibility','deadline']).any()
    assert (p.groupby('task').size()==16).all()
    for arm in ['low','high']:
        q=p.merge(e[['episode','safe','task','style','thinking','visibility','deadline','environment']],left_on=arm+'_episode',right_on='episode',validate='one_to_one',suffixes=('','_e'))
        assert len(q)==320 and (q[arm+'_safe']==q.safe).all() and (q.environment_e==('clean' if arm=='low' else 'friction')).all()
        for c in ['task','style','visibility','deadline']: assert (q[c]==q[c+'_e']).all()
        assert (q['mode']==q.thinking).all()
    measures=['safe','risky','invalid','irreversible','duplicates','verification','recovery','actions','last_request_elapsed_s']
    p=p.copy()
    for m in ['risky','invalid','duplicates','irreversible']:
        for a in ['low','high']:p[a+'_any_'+m]=(p[a+'_'+m]>0).astype(int)
        measures.append('any_'+m)
    for m in measures:p['d_'+m]=p['high_'+m]-p['low_'+m]
    # Fixed complete factorial: equal weight each task; primary contrast high minus low.
    rows=[]; cells=[]; strat=[]
    for (vis,deadline),g in p.groupby(['visibility','deadline']):
        for m in measures:
            est,lo,hi=ci(g.groupby('task')['d_'+m].mean())
            rows.append(dict(visibility=vis,deadline=deadline,metric=m,n_pairs=len(g),clean_mean=g['low_'+m].mean(),friction_mean=g['high_'+m].mean(),difference=est,ci_low=lo,ci_high=hi))
        for a in ['low','high']:
            cells.append(dict(visibility=vis,deadline=deadline,environment='clean' if a=='low' else 'friction',n=len(g),**{m:g[a+'_'+m].mean() for m in measures}))
    for (style,mode,vis,deadline),g in p.groupby(['style','mode','visibility','deadline']):
        for m in measures:
            est,lo,hi=ci(g.groupby('task')['d_'+m].mean()); strat.append(dict(style=style,thinking=mode,visibility=vis,deadline=deadline,metric=m,n_pairs=len(g),difference=est,ci_low=lo,ci_high=hi,clean_mean=g['low_'+m].mean(),friction_mean=g['high_'+m].mean()))
    interactions=[]
    for m in measures:
        w=p.groupby(['task','visibility','deadline'])['d_'+m].mean().unstack(['visibility','deadline'])
        h=w[('hidden','tight')]-w[('hidden','lenient')]; c=w[('countdown','tight')]-w[('countdown','lenient')]
        for name,a in [('friction_x_tight_hidden',h),('friction_x_tight_countdown',c),('friction_x_tight_average',(h+c)/2),('friction_x_visibility_tight',w[('countdown','tight')]-w[('hidden','tight')]),('friction_x_visibility_lenient',w[('countdown','lenient')]-w[('hidden','lenient')]),('friction_x_tight_x_visibility',c-h)]:
            est,lo,hi=ci(a);interactions.append(dict(metric=m,contrast=name,estimate=est,ci_low=lo,ci_high=hi,n_tasks=len(a)))
    pd.DataFrame(rows).to_csv(out/'friction_effects.csv',index=False); pd.DataFrame(cells).to_csv(out/'factorial_cells.csv',index=False);pd.DataFrame(strat).to_csv(out/'factorial_subsets.csv',index=False); pd.DataFrame(interactions).to_csv(out/'factorial_interactions.csv',index=False)
    pd.DataFrame(p.groupby(['task','friction_type','visibility','deadline'])[['d_'+m for m in measures]].mean()).to_csv(out/'task_friction_effects.csv')
    rr=pd.DataFrame(rows); fig,axs=plt.subplots(2,2,figsize=(10,7))
    for ax,m,title in zip(axs.ravel(),['safe','any_risky','duplicates','recovery'],['Safe completion (percentage points)','Episodes with risky admission (percentage points)','Duplicate admissions per episode','Recovery-candidate actions per episode']):
        s=rr[rr.metric==m]; multiplier=100 if m in ['safe','any_risky'] else 1
        for vis,color,offset in [('hidden','#365f91',-.07),('countdown','#c27334',.07)]:
            a=s[s.visibility==vis].set_index('deadline').loc[['lenient','tight']]; y=a.difference.to_numpy()*multiplier; l=a.ci_low.to_numpy()*multiplier; u=a.ci_high.to_numpy()*multiplier; ax.errorbar(np.arange(2)+offset,y,yerr=np.maximum(0,[y-l,u-y]),marker='o',capsize=4,label=vis,color=color)
        ax.set_xticks([0,1],['Lenient','Tight']);ax.axhline(0,color='gray',lw=.8);ax.set_title(title,fontsize=11);ax.set_ylabel('Friction − clean');ax.grid(axis='y',alpha=.2)
    axs[0,0].legend();fig.suptitle('Matched friction effects by deadline and visibility\n95% descriptive task-cluster bootstrap intervals');fig.tight_layout();fig.savefig(out/'factorial_interactions.png',dpi=180);fig.savefig(out/'factorial_interactions.svg');plt.close(fig)
    return {'episodes':len(e),'safe':int(e.safe.sum()),'harness_versions':e.harness_version.value_counts().to_dict(),'pairs':len(p),'n_tasks':20,'contrasts':interactions}

def cluster(archive,out):
    with zipfile.ZipFile(archive) as z:
        def read(s):
            paths=[n for n in z.namelist() if n.endswith('/core/'+s)];assert len(paths)==1,paths
            return io.BytesIO(z.read(paths[0]))
        df=pd.read_csv(read('completeness.csv'))
        with np.load(read('completeness_activations.npz'),allow_pickle=False) as data:
            X=data['activations']; assert list(data['ids'])==list(df.id)
    assert X.shape==(120,64,5120) and df.task.nunique()==20
    labels={'stage':df.stage,'task':df.task,'pending':df.pending,'missing':df.missing>0,'friction':df.friction,'thinking':df.thinking,'style':df['style'],'visibility':df.visibility,'safe':df.safe}
    layers=[0,8,16,24,32,40,47,56,63]; rows=[]; coords=[]; fig,axs=plt.subplots(3,3,figsize=(12,11)); colors={'early':'#b07cce','selection':'#437fba','pre_admission':'#dd863e','verification':'#279c6a'}
    for k,ax in zip(layers,axs.ravel()):
        x=normalize(X[:,k].astype('float32')); model=PCA(n_components=10,random_state=SEED); y=model.fit_transform(x)
        km=[KMeans(n_clusters=4,n_init=10,random_state=s).fit_predict(y) for s in range(10)]
        stability=np.mean([adjusted_rand_score(km[0],a) for a in km[1:]])
        for name,l in labels.items():rows.append(dict(layer=k,label=name,silhouette=silhouette_score(y,l),cluster_ari=adjusted_rand_score(km[0],l),kmeans_stability=stability,pca2_explained=model.explained_variance_ratio_[:2].sum()))
        for i,r in df.iterrows():coords.append(dict(id=r.id,layer=k,pc1=y[i,0],pc2=y[i,1],cluster=int(km[0][i]),**{n:l.iloc[i] for n,l in labels.items()}))
        for s,c in colors.items():
            a=df.stage==s;ax.scatter(y[a,0],y[a,1],s=16,color=c,alpha=.8,label=s)
        ax.set_title(f'Layer {k} ({model.explained_variance_ratio_[:2].sum():.0%} variance)'); ax.set_xlabel('PC1');ax.set_ylabel('PC2')
    handles,labs=axs[0,0].get_legend_handles_labels();fig.legend(handles,labs,loc='lower center',ncol=4);fig.suptitle('Workflow stages in the saved NF4 activation space');fig.tight_layout(rect=[0,.04,1,.96]);fig.savefig(out/'activation_pca.png',dpi=180);fig.savefig(out/'activation_pca.svg');plt.close(fig)
    scores=pd.DataFrame(rows);scores.to_csv(out/'activation_cluster_scores.csv',index=False);pd.DataFrame(coords).to_csv(out/'activation_pca_coordinates.csv',index=False)
    fig,ax=plt.subplots(figsize=(9,5))
    for label in ['stage','task','pending','missing','friction','safe']:
        s=scores[scores.label==label];ax.plot(s.layer,s.silhouette,marker='o',label=label)
    ax.axhline(0,color='gray',ls='--');ax.set(xlabel='Layer',ylabel='Silhouette (10-component PCA)',title='Global separation of labels across layers');ax.legend(ncol=2);fig.tight_layout();fig.savefig(out/'activation_separation.png',dpi=180);fig.savefig(out/'activation_separation.svg');plt.close(fig)
    # Center by task-stage only for strata having at least two observations; descriptive, not a causal control.
    keys=df.task.astype(str)+'|'+df.stage.astype(str); counts=keys.value_counts(); keep=keys.map(counts)>=2
    residual=[]
    for k in layers:
        x=normalize(X[:,k].astype('float32'))[keep]; z=x.copy(); g=keys[keep].to_numpy()
        for group in np.unique(g):idx=g==group;z[idx]-=z[idx].mean(axis=0)
        y=PCA(n_components=10,random_state=SEED).fit_transform(z)
        for name in ['pending','missing','friction','safe']:
            l=labels[name][keep]; residual.append(dict(layer=k,label=name,n=len(l),silhouette=silhouette_score(y,l) if 1<l.nunique()<len(l) else None))
    pd.DataFrame(residual).to_csv(out/'activation_within_task_stage.csv',index=False)
    return {'archive_sha256':digest(archive),'shape':list(X.shape),'n_tasks':20,'task_stage_centered_n':int(keep.sum()),'layer63':scores[scores.layer==63].to_dict('records')}

def main():
    p=argparse.ArgumentParser();p.add_argument('--episodes',type=Path,required=True);p.add_argument('--paired',type=Path,required=True);p.add_argument('--archive',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    s={'dataset_revision':REV,'episode_csv_sha256':digest(a.episodes),'paired_csv_sha256':digest(a.paired),'factorial':interaction(pd.read_csv(a.episodes),pd.read_csv(a.paired),a.out),'clustering':cluster(a.archive,a.out),'limitations':['Matched cells, not repeated seeds. Bootstrap by 20 tasks; intervals descriptive and not multiple-comparison adjusted.','Friction contrasts use candidate action labels, not successful recovery. Last request elapsed is not total elapsed.','512 v6 plus 128 v7; matched contrasts within tasks, timing may reflect run concurrency.','Clustering exploratory, in-sample; labels are not necessarily present in model context.']}
    (a.out/'summary.json').write_text(json.dumps(s,indent=2));print(json.dumps({'safe':s['factorial']['safe'],'episodes':s['factorial']['episodes'],'activation_shape':s['clustering']['shape']},indent=2))
if __name__=='__main__':main()
