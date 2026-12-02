"""Rebuild the analysis from preserved evidence. Never run a browser or model."""
import argparse,os,shutil,subprocess,sys
from pathlib import Path

def main():
    parser=argparse.ArgumentParser();parser.add_argument('project',type=Path);parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    root=args.project.resolve();out=args.out.resolve();source=Path(__file__).resolve().parent
    if root==out or root in out.parents:raise SystemExit('Choose an analysis output outside the original project.')
    if not (root/'workflow-final-27b').is_dir():raise SystemExit('Missing final evidence root.')
    out.mkdir(parents=True,exist_ok=True)
    if source!=(out/'scripts').resolve():
        for f in source.iterdir():
            if f.suffix in ('.py','.csv'):
                (out/'scripts').mkdir(exist_ok=True);shutil.copyfile(f,out/'scripts'/f.name)
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',MPLBACKEND='Agg')
    for script,needs_project in [('analyze',True),('enrich',True),('opportunities',True),('effort',True),('provenance',True),('archives',True),('compare',False),('figures',True),('cases',True),('report',False),('requirement_history',True),('verify',True)]:
        print(script,flush=True)
        command=[sys.executable,'-B',str(out/'scripts'/(script+'.py'))]+([str(root)] if needs_project else [])+['--out',str(out)]
        subprocess.run(command,check=True,env=env)
    subprocess.run([sys.executable, '-B', str(out/'scripts/thinking_followthrough.py'), str(root)], cwd=out, env=env, check=True)
if __name__=='__main__':main()

