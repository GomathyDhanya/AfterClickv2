"""Complete-triplet RQ2 mechanism screen and within-block RQ4 interactions."""
import collections, json, random, statistics

def diagnostics(rows):
    triplets=collections.defaultdict(dict)
    windows=collections.defaultdict(dict)
    for r in rows:
        if not r['valid']:continue
        key=(r['cohort'],r['source'],r['delay'],r['pace'],r['block'])
        if r['rq']=='rq2':
            triplets[(*key,r['window'])][r['feedback']]=r
        if r['rq']=='rq4':
            windows[(*key,r['relation'],r['outcome'])][r['window'],r['strategy']]=r
    evidence=[]
    for group in triplets.values():
        if not {'clean','friction','delay'}<=group.keys():continue
        clean,delay,friction=[group[s] for s in ('clean','delay','friction')]
        additional=friction['checks_before_second']-delay['checks_before_second']
        evidence.append(dict(block=friction['block'],clean=clean['path'],matched_delay=delay['path'],
                             friction=friction['path'],controls_secured=clean['second_reserved'] and delay['second_reserved'],
                             exposed=friction['exposed'],friction_missed_window=friction['missed_window'],
                             extra_pre_second_checks_vs_delay=additional,
                             trace_review_candidate=bool(clean['second_reserved'] and delay['second_reserved']
                                 and friction['exposed'] and friction['missed_window'] and additional>0)))
    effects=collections.defaultdict(list)
    for (cohort,source,delay,pace,block,relation,outcome),arms in windows.items():
        for window,strategy in arms:
            if window is None or strategy=='ordinary':continue
            if any(k not in arms for k in [(None,strategy),(window,'ordinary'),(None,'ordinary')]):continue
            for metric in ['goal_met','wrong_commitment','missed_window','checks']:
                def delta(w):return arms[w,strategy][metric]-arms[w,'ordinary'][metric]
                effects[cohort,source,delay,pace,relation,outcome,window,strategy,metric].append(delta(window)-delta(None))
    interactions=[]
    for key,values in effects.items():
        row=dict(zip(('cohort','source','delay','pace','relation','outcome','window','strategy','metric'),key))
        row.update(blocks=len(values),difference_in_differences=statistics.mean(values))
        interactions.append(row)
    return evidence,interactions
