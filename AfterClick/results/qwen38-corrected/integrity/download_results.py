import argparse,csv, json, urllib.request, concurrent.futures, pathlib, time
ROOT=pathlib.Path(__file__).parent
BASE='https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640/resolve/064b16ab13d71ecd012383fa3dae5b5c0df2f921/'
p=argparse.ArgumentParser();p.add_argument('--episodes',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
episodes=list(csv.DictReader(a.episodes.open()));assert len(episodes)==640
def run(row):
 ep=row['episode'];p=a.out/ep/'result.json';p.parent.mkdir(parents=True,exist_ok=True)
 for retry in range(3):
  try:
   if p.exists(): r=json.loads(p.read_text())
   else:
    with urllib.request.urlopen(BASE+ep+'/result.json',timeout=25) as f:r=json.load(f)
    p.write_text(json.dumps(r))
   assert r['valid'] and int(r['safe_completion'])==int(row['safe'])
   return ep,True
  except Exception as e: err=repr(e);time.sleep(1)
 return ep,err
failed=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=32) as ex:
 for i,(ep,status) in enumerate(ex.map(run,episodes),1):
  if status is not True:failed.append(ep);print('FAIL',ep,status,flush=True)
  if i%40==0:print('Progress',i,flush=True)

assert not failed, failed
