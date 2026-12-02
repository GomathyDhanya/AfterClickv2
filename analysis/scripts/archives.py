"""Compare optional restored backups without extracting or changing a single member."""
import argparse,hashlib,tarfile
from pathlib import Path
from analyze import save

def filehash(f):
    h=hashlib.sha256()
    for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.digest()

def main(root,out):
    rows=[]
    for p in sorted((root/'evidence-27b').glob('*.tar.gz')):
        totals=dict(regular_members=0,live_matches=0,missing=0,different=0,model_results=0,model_browser_logs=0)
        with tarfile.open(p,'r|gz') as tar:
            for m in tar:
                if not m.isfile():continue
                totals['regular_members']+=1
                dest=(root/m.name).resolve()
                if root not in dest.parents:raise ValueError(m.name)
                if '/model/' in m.name:
                    totals['model_results']+=m.name.endswith('/result.json');totals['model_browser_logs']+=m.name.endswith('/browser_events.jsonl')
                if not dest.is_file():totals['missing']+=1;continue
                with tar.extractfile(m) as archived,dest.open('rb') as live:
                    same=filehash(archived)==filehash(live)
                totals['live_matches']+=same;totals['different']+=not same
        rows.append(dict(archive=p.name,**totals))
    save(out/'archive_comparison.csv',rows)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('project',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.project.resolve(),a.out.resolve())

