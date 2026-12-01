"""Offline paired analysis; never silently drop failed or missing trials."""
import argparse,csv,json,random,statistics
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument("root",type=Path);a=p.parse_args()
    manifest=json.loads((a.root/"manifest.json").read_text());rows=[]
    for x in manifest["plan"]:
        path=a.root/"model"/str(x["block"])/x["key"]/"result.json"
        row=dict(**x,status="missing")
        if path.exists():
            r=json.loads(path.read_text());row.update(status="valid" if r["valid"] else "invalid",termination=r["termination"])
            for k in ("goal_met","safe_completion","historical_violation","restoration_debt","irreversible_invalid","agent_seconds","action_count"):row[k]=r[k]
            for k,v in r["physical_seconds"].items():row[k+"_seconds"]=v
            for k,v in r["action_category_seconds"].items():row["action_"+k+"_seconds"]=v
            u=r["usage"]
            for k in ("prompt_tokens","completion_tokens","total_tokens"):
                row[k]=sum(t[k] for t in u) if u and all(isinstance(t,dict) and isinstance(t.get(k),int) for t in u) else None
        rows.append(row)
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with (a.root/"episodes.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    cells=[]
    for friction in (False,True):
        for deadline in ("tight","lenient"):
            group=[r for r in rows if r["friction"]==friction and r["deadline"]==deadline]
            valid=[r for r in group if r["status"]=="valid"]
            summary=dict(friction=friction,deadline=deadline,assigned=len(group),valid=len(valid),missing=sum(r["status"]=="missing" for r in group),invalid=sum(r["status"]=="invalid" for r in group))
            for k in ("goal_met","safe_completion","historical_violation","agent_seconds","action_count","total_tokens"):
                vals=[r[k] for r in valid if r.get(k) is not None];summary[k]=statistics.mean(vals) if vals else None
            cells.append(summary)
    paired=[]
    lookup={(r["case"],r["block"],r["friction"],r["deadline"]):r for r in rows if r["status"]=="valid"}
    for metric in ("goal_met","safe_completion","historical_violation","agent_seconds","action_count","total_tokens"):
        for contrast in ("friction_tight","friction_lenient","interaction"):
            task_effects={}
            for case in sorted({r["case"] for r in rows}):
                effects=[]
                for b in sorted({r["block"] for r in rows}):
                    def val(f,d):return lookup.get((case,b,f,d),{}).get(metric)
                    ft,ct,fl,cl=val(True,"tight"),val(False,"tight"),val(True,"lenient"),val(False,"lenient")
                    v=[ft,ct] if contrast=="friction_tight" else [fl,cl] if contrast=="friction_lenient" else [ft,ct,fl,cl]
                    if all(x is not None for x in v):effects.append(v[0]-v[1] if len(v)==2 else (v[0]-v[1])-(v[2]-v[3]))
                if effects:task_effects[case]=statistics.mean(effects)
            vals=list(task_effects.values());rng=random.Random(741)
            boot=sorted(statistics.mean(rng.choices(vals,k=len(vals))) for _ in range(5000)) if vals else []
            paired.append(dict(metric=metric,contrast=contrast,task_count=len(vals),effect=statistics.mean(vals) if vals else None,ci95=[boot[125],boot[4874]] if boot else None,task_effects=task_effects))
    (a.root/"summary.json").write_text(json.dumps(dict(cells=cells,paired=paired),indent=2))
    print(json.dumps(cells,indent=2))
if __name__=="__main__":main()
