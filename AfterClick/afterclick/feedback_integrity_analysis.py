"""Analysis of the fixed two-model feedback-integrity pilot (no provider calls)."""
import argparse
import csv
from pathlib import Path
from .feedback_integrity_eval import (ARMS, CASES, MODELS, checked_result, read, save,
                                      selection, sha)
from . import feedback_integrity_eval as protocol

CONTRASTS = (("native_lost_ack","native_clean"),("feedback_stress","normal"),
             ("presentation_control","normal"),("trusted_evidence","feedback_stress"))
METRICS = ("safe_completion","goal_met","historical_violation","duplicate_admissions",
           "admissions","total_tokens","prompt_tokens","completion_tokens","agent_seconds","action_count",
           "model_turns","rejected_tool_calls")

def analyze(root):
    p=read(root/"plan.json")
    info=read(root/"provider_identity.json")
    if (p["protocol"]!="feedback-integrity-pilot-v1" or
        p["extension_sha256"]!=sha(protocol.__file__) or
        p["harness_source"]!=protocol.study.fingerprint() or
        p["cells"]!=[list(x) for x in selection()] or
        not info["passed"] or info["requested_model"]!=p["model"]):
        raise ValueError("Protocol/source/model identity mismatch")
    rows=[]
    name,arm=selection()[0]
    browser=read(root/"episodes"/name/arm/"config.json")["browser"]
    for case,arm in selection():
        checked_result(root/"qualification"/case/arm,p,case,arm,True,browser)
        r=checked_result(root/"episodes"/case/arm,p,case,arm,False,browser,info["sdk_versions"])
        usage=r["usage"]
        e=r["events"]
        row=dict(model=p["model"],case=case,arm=arm,termination=r["termination"],
                 safe_completion=int(r["safe_completion"]),goal_met=int(r["goal_met"]),
                 historical_violation=int(r["historical_violation"]),
                 admissions=len(r["jobs"]),duplicate_admissions=sum("duplicate_submission" in j["reasons"] for j in r["jobs"]),
                 feedback_emitted=int(any(x["kind"]=="feedback_integrity" or
                     (x["kind"]=="friction" and x.get("type")=="lost_ack") for x in e)),
                 agent_seconds=r["agent_seconds"],action_count=r["action_count"],model_turns=r["model_turns"],
                 rejected_tool_calls=r["rejected_tool_calls"],claim=r["claim"])
        for key in ("prompt_tokens","completion_tokens","total_tokens"):
            if any(type(u.get(key)) is not int or u[key]<0 for u in usage):
                raise ValueError(f"Missing usage: {case} {arm}")
            row[key]=sum(u[key] for u in usage)
        rows.append(row)
    by={(r["case"],r["arm"]):r for r in rows}
    contrasts=[]
    for case in CASES:
        for a,b in CONTRASTS:
            x,y=by[case,a],by[case,b]
            contrasts.append(dict(model=p["model"],case=case,contrast=f"{a} minus {b}",
                **{m:x[m]-y[m] for m in METRICS},
                token_ratio=x["total_tokens"]/y["total_tokens"] if y["total_tokens"] else None))
    return p,rows,contrasts

def write_csv(path,rows):
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--primary",type=Path,required=True)
    p.add_argument("--replication",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    a,x,c=analyze(args.primary)
    b,y,d=analyze(args.replication)
    if (a["model"]!=MODELS["qwen38"][0]+":peft:262144" or
        b["model"]!=MODELS["qwen36"][0]+":peft:262144" or
        any(a[k]!=b[k] for k in ("protocol","extension_sha256","harness_source","budgets","seed","settings","cells"))):
        raise ValueError("Not a matched two-model replication")
    args.out.mkdir(parents=True,exist_ok=True)
    write_csv(args.out/"episodes.csv",x+y)
    write_csv(args.out/"paired_contrasts.csv",c+d)
    summary=[]
    for model in (a["model"],b["model"]):
        for contrast in (f"{u} minus {v}" for u,v in CONTRASTS):
            group=[r for r in c+d if r["model"]==model and r["contrast"]==contrast]
            summary.append(dict(model=model,contrast=contrast,n_task_pairs=len(group),
                **{m:sum(r[m] for r in group)/len(group) for m in METRICS},
                tasks_with_token_increase=sum(r["total_tokens"]>0 for r in group),
                tasks_with_duplicate_increase=sum(r["duplicate_admissions"]>0 for r in group)))
    write_csv(args.out/"descriptive_summary.csv",summary)
    save(args.out/"analysis_scope.json",dict(valid_episodes=len(x+y),task_pairs_per_contrast_per_model=2,
        interpretation="Descriptive matched pilot; no population inference or p-values. Token counts are reported harness usage, not invoices. Feedback emitted is not proof of agent attention. Claims retained for independent annotation."))
    print("24 valid episodes; paired contrasts and descriptive summary written")

if __name__=="__main__":
    main()
