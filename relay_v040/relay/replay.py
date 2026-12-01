"""Create an offline trajectory viewer. Use only with synthetic test runs."""
import json, pathlib, argparse, html, base64

def read(path):
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()] if path.exists() else []
def build(root):
    root=pathlib.Path(root); events=read(root/'events.jsonl')+read(root/'browser_events.jsonl');events.sort(key=lambda e:e.get('monotonic_ns',0));start=min((e.get('monotonic_ns',0) for e in events),default=0); rows=[]
    for e in events:
        kind=e.get('kind',''); payload={k:v for k,v in e.items() if k not in ('kind','monotonic_ns','utc','elapsed_ms','wall_time','request','response')}; obs=e.get('screenshot'); media=''
        if obs and (root/obs).exists():
            media='<details><summary>Observation '+html.escape(e.get('observation_id',''))+'</summary><img alt="Recorded screenshot" src="data:image/png;base64,'+base64.b64encode((root/obs).read_bytes()).decode()+'"><pre>'+html.escape((root/e['accessibility']).read_text())+'</pre></details>'
        if kind in ('model_start','model_end'):payload['note']='Full model payload is retained in browser_events.jsonl.'
        rows.append(f'<tr><td>{(e.get("monotonic_ns",0)-start)/1e9:.3f}</td><td>{html.escape(e.get("utc",""))}</td><td>{html.escape(e.get("source","browser"))}</td><td><b>{html.escape(kind)}</b>{media}<details><summary>Event data</summary><pre>{html.escape(json.dumps(payload,indent=2))}</pre></details></td></tr>')
    output=root/'trajectory.html';output.write_text('<!doctype html><meta charset="utf-8"><title>AfterClick trajectory</title><style>body{font:15px system-ui;color:#17283e;margin:32px}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ddd;padding:9px;text-align:left;vertical-align:top}img{max-width:780px;width:100%}pre{white-space:pre-wrap;overflow-wrap:anywhere}td:first-child{font-variant-numeric:tabular-nums}</style><h1>AfterClick trajectory</h1><p>Recorded events merged by monotonic time on the same host. Causal relationships require operation and request IDs. Screenshots and accessible text are preserved in their original files.</p><table><tr><th>Elapsed s</th><th>UTC</th><th>Source</th><th>Event</th></tr>'+''.join(rows)+'</table>');return output
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run');a=p.parse_args();print(build(a.run))
