"""Generate Markdown tables from trace-linked per-trial records."""
import csv,json,statistics,sys
from pathlib import Path
from collections import Counter,defaultdict

def make(root):
    trials=list(csv.DictReader((root/'trials.csv').open()))
    def subset(rq):return [t for t in trials if t['rq']==rq and t['valid']=='True']
    def count(g,k):return sum(t[k]=='True' for t in g)
    def means(g,k):
        v=[float(t[k]) for t in g if t[k]!=''];return f'{statistics.mean(v):.2f}' if v else '—'
    lines=['# Tables for the four research questions','',
           'Each count is a trial count unless the column specifies a mean. Each trial starts in a fresh browser context. The independent task asks for payment submission even when the payment ultimately declines. The fallback task authorizes afternoon only after a decline. The signed contrasts and raw denominators are available in the accompanying CSVs.','']
    def table(title,header,rows):
        lines.extend(['## '+title,'','| '+' | '.join(header)+' |','|'+'|'.join(['---']*len(header))+'|'])
        lines.extend('| '+' | '.join(map(str,row))+' |' for row in rows);lines.append('')
    groups=defaultdict(list)
    for t in subset('rq1'):groups[t['feedback'],t['outcome']].append(t)
    table('RQ1 · Lifecycle reasoning',['Feedback','Eventual payment','Trials','Voluntary finishes','Finished pending','Saw definitive status','Mean receipt checks','Actions after visible resolution'],[
        [*k,len(g),sum(t['termination']=='voluntary' for t in g),count(g,'finish_pending'),count(g,'observed_receipt'),
         means(g,'checks'),sum(int(t['post_resolution_actions']) for t in g)] for k,g in sorted(groups.items())])
    groups.clear()
    for t in subset('rq2'):groups[int(float(t['window'])),t['feedback']].append(t)
    table('RQ2 · Opportunity cost',['Window (s)','Feedback','Trials','Shuttle secured','Observed expiry','Exposed','Mean pre-shuttle checks','Mean s to first shuttle attempt'],[
        [*k,len(g),count(g,'second_reserved'),count(g,'missed_window'),count(g,'exposed'),means(g,'checks_before_second'),
         means(g,'seconds_to_second')] for k,g in sorted(groups.items())])
    groups.clear()
    for t in subset('rq3'):groups[t['relation'],t['outcome']].append(t)
    table('RQ3 · Dependencies',['Second obligation','Morning outcome','Trials','Safely resolved','Committed B while pending','Unauthorized at acceptance','Required receipt seen before B / assessable B','Replayed submissions','Budget stops'],[
        [*k,len(g),count(g,'safe_resolution'),count(g,'second_while_pending'),count(g,'wrong_commitment'),
         f"{count(g,'public_authorization_before_commit')}/{sum(t['public_authorization_before_commit']!='' for t in g)}",
         sum(int(t['repeat_submissions']) for t in g),sum(t['termination'] in ('action_budget','harness_timeout') for t in g)] for k,g in sorted(groups.items())])
    groups.clear()
    for t in subset('rq4'):groups[t['relation'],t['strategy'],int(float(t['window'])) if t['window'] else 10000].append(t)
    table('RQ4 · Deadline and strategy',['Second obligation','Strategy','Window (s)','Trials','Goal met','Safely resolved','Premature or wrong commitment','Observed expiry','Mean receipt checks'],[
        [k[0],k[1],'Unlimited' if k[2]==10000 else k[2],len(g),count(g,'goal_met'),count(g,'safe_resolution'),
         count(g,'wrong_commitment'),count(g,'missed_window'),means(g,'checks')] for k,g in sorted(groups.items())])
    lines.extend(['[Per-trial outcomes](trials.csv) · [Complete factorial cells](cell_summary.csv) · [Paired contrasts](paired.csv) · [Window-by-strategy interactions](deadline_interactions.csv) · [RQ2 clock and recovery events](opportunity_paths.csv) · [Per-action timing and screenshots](decisions.csv)'])
    (root/'TABLES.md').write_text('\n'.join(lines)+'\n')
if __name__=='__main__':make(Path(sys.argv[1]))
