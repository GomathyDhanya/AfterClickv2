"""Fail offline regeneration if evidence reconciliations, file links or cohort counts drift."""
import argparse,csv,json
from pathlib import Path
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import unquote,urlsplit
class Links(HTMLParser):
    def __init__(self):super().__init__();self.targets=[]
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if k in ('href','src') and v:self.targets.append(v)
def main(root,out):
    def rows(f):return list(csv.DictReader((out/(f+'.csv')).open()))
    inv=rows('inventory');r=rows('trajectories');a=rows('actions');q=rows('qualification');checks=rows('checks')
    assert len(r)==len(set(x['episode'] for x in r))==320
    assert Counter(x['status'] for x in inv)=={'valid':320,'archived endpoint_error':1}
    assert all(x[k]=='True' for x in checks for k in ('configuration_ok','actions_ok','turns_ok','usage_ok','timeline_ok','observations_ok'))
    assert all(not x['replay_discrepancies'] and all(int(x[k])==0 for k in ('text_mismatch','image_mismatch','settings_mismatch','overlap_ns')) for x in checks)
    assert len({x['unique_cell'] for x in q})==80 and all(x[k]=='True' for x in q for k in ('qualified','safe','source_ok','deadline_ok','copied_result_equal','copied_config_equal'))
    assert len(rows('matched_pairs'))==640 and len(rows('matched_fields'))==42
    assert len(a)==8939 and sum(bool(x['action_type']) for x in a)==8585
    assert sum(int(x['safe']) for x in r)==4 and sum(int(x['duplicate_jobs']) for x in r)==282
    assert all(abs(sum(float(x[k]) for k in ('model_s','capture_s','browser_action_s','residual_s'))-float(x['agent_s']))<.00001 for x in r)
    assert all((root/x['root']/'result.json').is_file() for x in inv)
    prov=json.loads((out/'provenance.json').read_text());assert prov['calibration_matches'] and prov['previous_qualification_fingerprint_verified'] and prov['before_archived_attempt']==216
    for f in out.rglob('*.html'):
        l=Links();l.feed(f.read_text())
        for url in l.targets:
            parts=urlsplit(url)
            if not parts.scheme and parts.path:assert (f.parent/unquote(parts.path)).exists(),(f,url)
    for f in (out/'figures').glob('*.png'):
        assert f.read_bytes().startswith(b'\x89PNG') and f.with_suffix('.pdf').is_file() and f.with_suffix('.svg').is_file()
    assert len(rows('case_images'))==36
    print('Verified inventory, input alignment, evaluator replay, timing, expected results, all gallery/report links and figure formats.')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('project',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.project.resolve(),a.out.resolve())

