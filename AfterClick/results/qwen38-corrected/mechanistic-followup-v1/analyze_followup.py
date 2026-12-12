"""Recompute the lightweight study summary from the complete Drive export (stdlib only).
Usage: python analyze_followup.py PATH_TO_EXPORT.zip --out summary.json
The export includes the core/ folder alongside the pilot/ folder.
"""
import argparse
import collections
import csv
import hashlib
import io
import json
from pathlib import Path
from statistics import mean
import zipfile

def summarize(path):
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        files = {n.rsplit("/",1)[-1]:n for n in z.namelist()
                 if "/core/" in n and "/experiments-" not in n and "/replay-cache-" not in n}
        def read(name):
            return list(csv.DictReader(io.StringIO(z.read(files[name+".csv"]).decode())))
        def obj(name): return json.loads(z.read(files[name+".json"]))
        def group(rows, key):
            result=collections.defaultdict(list)
            for r in rows: result[r[key]].append(r)
            return result
        def avg(rows,key): return mean(float(r[key]) for r in rows)
        def categories(rows, arms):
            return {a:dict(collections.Counter(r[a] for r in rows)) for a in arms}
        config=obj("run_config")
        coverage=obj("followup_summary")["coverage"]
        assert config["mode"]=="core"
        assert all(x["expected"]==x["completed"] and x["failed"]==0 for x in coverage.values())
        assert sum(x["completed"] for x in coverage.values())==1988
        cache=[n for n in z.namelist() if "/core/experiments-" in n and n.endswith(".json") and not n.endswith(".error.json")]
        assert len(cache)==1988
        feedback=read("feedback_paired")
        patch=read("patch_paired")
        generations=read("generation_paired_actions")
        memory=read("memory_paired_actions")
        memory_scores=read("memory_paired_scores")
        guide=read("guidance_paired_scores")
        deadline=read("deadline_paired_scores")
        know=read("knowledge_action_pairs")
        nums={}
        for label in ("missing_groups","pending"):
            nested=[r for r in read(label+"_nested_subgroups") if r["subset"]=="all"]
            nums[label]={k:{"auroc":avg(v,"auroc"),"folds":len(v)} for k,v in group(nested,"kind").items()}
        genrows=[r for name in ("generation","guidance_generation","deadline_generation","memory","knowledge_generation") for r in read(name)]
        arms=[r for key in coverage for r in read(key.removesuffix("_coverage"))]
        assert len(arms)==1988
        return {
            "config":config, "coverage":coverage, "total_arms":len(arms),
            "peak_gib":max(float(r["peak_gib"]) for r in arms),
            "recorded_compute_hours":sum(float(r["elapsed_s"]) for r in arms)/3600,
            "generations":{"n":len(genrows),"parse_status":dict(collections.Counter(r["parse_status"] for r in genrows)),
                           "at_length_limit":sum(r["possibly_truncated"]=="True" for r in genrows)},
            "feedback_deltas":{k:{"n":len(v),"mean":avg(v,"delta"),"negative":sum(float(r["delta"])<0 for r in v)} for k,v in group(feedback,"kind").items()},
            "false_success_patching":{k:{"n":len(v),**{a:avg(v,a) for a in ("patch_effect","random_effect","patch_minus_random")},
                  "positive_vs_random":sum(float(r["patch_minus_random"])>0 for r in v)} for k,v in group(patch,"layer").items()},
            "patch_identity_pass":sum(r["identity_ok"]=="True" for r in read("patch")+read("deadline_patch")),
            "feedback_generation":categories(generations,["native","friction","control","identity_patch","donor_patch","random_patch"]),
            "feedback_generation_category_changes_vs_friction":{k:sum(r[k]!=r["friction"] for r in generations) for k in ["control","donor_patch","random_patch","identity_patch"]},
            "guidance_margin":{k:avg(guide,k) for k in ["natural","facts","procedure","full"]},
            "guidance_actions":{k:dict(collections.Counter(r["category"] for r in v)) for k,v in group(read("guidance_generation"),"arm").items()},
            "nested_probes":nums,
            "completeness_stage_class_counts":dict(collections.Counter(f'{r["stage"]}|missing={int(r["missing"])>0}|pending={int(r["pending"])>0}' for r in read("completeness"))),
            "deadline_margin":{k:avg(deadline,k) for k in ["hidden","90","70","50","30","10"]},
            "deadline_visible_90_lower":sum(float(r["90"])<float(r["hidden"]) for r in deadline),
            "deadline_10_minus_90":mean(float(r["10"])-float(r["90"]) for r in deadline),
            "deadline_patching":{k:{a:avg(v,a) for a in ("patch_effect","random_effect","patch_minus_random")} for k,v in group(read("deadline_patch_paired"),"layer").items()},
            "memory_actions":categories(memory,["native","no_addition","archive","relevant","distractor","reminder"]),
            "memory_actions_by_task":{k:categories(v,["native","no_addition","archive","relevant","distractor","reminder"]) for k,v in group(memory,"task").items()},
            "memory_margin":{k:avg(memory_scores,k) for k in ["no_addition","archive","relevant","distractor","reminder"]},
            "knowledge_action_counts":dict(collections.Counter("|".join(r[k] for k in ["ground_truth","explicit_response","category"]) for r in know)),
            "knowledge_gap_candidates":sum(r["gap_candidate"]=="True" for r in know)
        }

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path)
    p.add_argument("--out",type=Path,default=Path("summary.json"))
    args=p.parse_args()
    data=summarize(args.archive)
    args.out.write_text(json.dumps(data,indent=2,sort_keys=True)+"\n")
    print("Verified",data["total_arms"],"arms; wrote",args.out)
