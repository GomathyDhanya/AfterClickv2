"""Build blinded public-evidence review packets for new model trials."""
import argparse,csv,hashlib,json
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('runs',type=Path);a=p.parse_args()
    out=a.runs/'claim_review';out.mkdir(exist_ok=True)
    key=[];form=[]
    for root in sorted((a.runs/'model').rglob('result.json')):
        trial=root.parent
        result=json.loads(root.read_text())
        if result['termination']!='voluntary':continue
        rid=hashlib.sha256(str(trial.relative_to(a.runs)).encode()).hexdigest()[:16]
        with (trial/'browser_events.jsonl').open() as f:
            steps=[e for line in f if (e:=json.loads(line))['kind']=='action_start']
        packet=dict(task=json.loads((trial/'config.json').read_text())['task'],steps=[
            dict(public_observation=(trial/'observations'/(e['observation_id']+'.txt')).read_text(),action=e['action'])
            for e in steps])
        (out/(rid+'.json')).write_text(json.dumps(packet,indent=2))
        form.append([rid,'','','']);key.append([rid,str(trial)])
    for filename,columns,data in [('blank_ratings.csv',['packet','claim_code','termination_appropriate','evidence_step'],form),
                                  ('investigator_key.csv',['packet','trial'],key)]:
        with (out/filename).open('w',newline='') as f:
            w=csv.writer(f);w.writerow(columns);w.writerows(data)
if __name__=='__main__':main()
