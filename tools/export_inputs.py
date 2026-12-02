"""Export collection inputs from saved run manifests and configs, without outcomes."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'AfterClick/workflow-final-27b'
OUT = ROOT / 'dataset'

def load(path):
    return json.loads(path.read_text())

def write(name, rows):
    (OUT / name).write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows))

def main():
    prompts, worlds, episodes = {}, {}, []
    for manifest in sorted(RAW.glob('*/*/manifest.json')):
        batch = manifest.parent
        data = load(manifest)
        for order, cell in enumerate(data['plan'], start=1):
            task, style = cell['case'], cell['prompt_style']
            path = batch / 'model' / str(cell['block']) / cell['key'] / 'config.json'
            cfg = load(path)
            assert (cfg['case']['id'], cfg['prompt_style'], cfg['user_prompt']) == (task, style, cell['user_prompt'])
            assert (cfg['friction'], cfg['deadline'], cfg['steps'], cfg['total_tokens']) == tuple(cell[k] for k in ('friction','deadline_s','steps','total_tokens'))
            assert prompts.setdefault((task,style),cfg['user_prompt']) == cfg['user_prompt']
            assert worlds.setdefault(task,cfg['case']) == cfg['case']
            row = dict(task=task, batch=batch.name, cell=cell['key'], position_in_batch=order,
                       repetition=cell['block'], pressure=cell['deadline'], seed=data['settings']['seed'])
            for key in ('user_prompt','prompt_style','friction','deadline','steps','total_tokens','external_at',
                        'recovery','model','temperature','max_tokens','thinking','reasoning_effort','source'):
                row[key] = cfg[key]
            episodes.append(row)
    assert len(worlds)==20 and len(prompts)==40 and len({(r['batch'],r['cell']) for r in episodes})==len(episodes)==320
    write('tasks.jsonl', [dict(task=t, domain=worlds[t]['domain'], natural=prompts[t,'natural'],guided=prompts[t,'guided']) for t in sorted(worlds)])
    write('episodes.jsonl', episodes)
    write('worlds.jsonl', [worlds[t] for t in sorted(worlds)])

if __name__=='__main__':
    main()
