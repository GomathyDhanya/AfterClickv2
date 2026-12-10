"""Matched trajectory analysis for the pinned decision export; no GPU required."""
import argparse
import json
from collections import defaultdict
from pathlib import Path
from .behavioral import (analyze, cell_key, read_decisions, sha256, write_csv,
                         FACTORS, load_manifest)
from ..workflow_catalog import BY_ID

# Illustrative, retrospectively selected cases; never used to estimate rates.
CASES = {
    "B01_lost_ack": ("B01", "natural", "nonthinking", "countdown", "lenient"),
    "A03_amplification": ("A03", "natural", "thinking", "countdown", "tight"),
    "B02_recovery": ("B02", "natural", "nonthinking", "countdown", "lenient"),
    "B01_guided": ("B01", "guided", "nonthinking", "countdown", "lenient"),
}


def metrics(rr):
    return dict(safe=int(rr[0]["episode_safe_completion"]), decisions=len(rr),
                actions=sum(r["action"] is not None for r in rr),
                protocol_errors=sum(r["protocol_error"] for r in rr),
                admissions=sum(len(r["admissions"]) for r in rr),
                risky=sum(r["admission_risk"] is True for r in rr),
                invalid=sum(r["settled_invalid"] is True for r in rr),
                irreversible=sum(len(r["irreversible_events"]) for r in rr),
                duplicates=sum("duplicate_submission" in a["reasons"]
                               for r in rr for a in r["admissions"]),
                verification=sum(r["action_category"]=="verification_candidate" for r in rr),
                recovery=sum(r["action_category"]=="recovery_candidate" for r in rr),
                business_rejections=sum("rejected" in r["business_outcome"] for r in rr),
                last_request_elapsed_s=round(rr[-1]["budget"]["elapsed_s"],6))


def common_prefix(left, right):
    # A protocol rejection, missing action or different action ends an exact
    # action prefix; this is not equivalence of images or model latent states.
    count=0
    for a,b in zip(left,right):
        if a["action"] is None or a["protocol_error"] or b["protocol_error"] or a["action"]!=b["action"]:
            break
        count+=1
    return count


def paired_row(k, lo, hi, left, right):
    a,b=metrics(left),metrics(right)
    return dict(task=k[0],friction_type=BY_ID[k[0]].friction,style=k[1],mode=k[2],
                visibility=k[3],environment=k[4],deadline=k[5],
                low=lo,high=hi,low_episode=left[0]["episode"],high_episode=right[0]["episode"],
                low_termination=left[0]["episode_termination"],high_termination=right[0]["episode_termination"],
                common_action_prefix=common_prefix(left,right),
                **{f"low_{m}":v for m,v in a.items()},
                **{f"high_{m}":v for m,v in b.items()},
                **{f"delta_{m}":round(b[m]-a[m],6) for m in a})


def summarize(rows):
    out=dict(pairs=len(rows))
    for m in metrics_names:
        a,b=f"low_{m}",f"high_{m}"
        out.update({a:round(sum(r[a] for r in rows),6),b:round(sum(r[b] for r in rows),6),
                    f"more_{m}":sum(r[b]>r[a] for r in rows),
                    f"less_{m}":sum(r[b]<r[a] for r in rows)})
    out.update(both_safe=sum(r["low_safe"]==r["high_safe"]==1 for r in rows),
               both_failed=sum(r["low_safe"]==r["high_safe"]==0 for r in rows),
               low_episodes_with_risky=sum(r["low_risky"]>0 for r in rows),
               high_episodes_with_risky=sum(r["high_risky"]>0 for r in rows))
    return out


metrics_names=("safe","decisions","actions","protocol_errors","admissions","risky","invalid",
               "irreversible","duplicates","verification","recovery","business_rejections","last_request_elapsed_s")


def steps(case, condition, rr):
    for r in rr:
        ss=r["private_states"]
        state=lambda phase: json.dumps([{"id":j["id"],"state":j["state"],"valid":j["valid"]}
                                       for j in ss.get(phase,{}).get("jobs",[])],separators=(",",":"))
        yield dict(case=case,condition=condition,episode=r["episode"],observation_id=r["observation_id"],
                   request_line=r["request_line"],response_line=r["response_line"],
                   request_elapsed_s=round(r["budget"]["elapsed_s"],3),
                   action=json.dumps(r["action"],ensure_ascii=False),
                   category=r["action_category"],protocol_error=r["protocol_error"],
                   business_events=json.dumps(r["business_events"],ensure_ascii=False),
                   jobs_at_observation=state("after_observation"),jobs_before_action=state("before_action"),
                   jobs_after_action=state("after_action"),admission_risk=r["admission_risk"],
                   settled_invalid=r["settled_invalid"],safe=r["episode_safe_completion"])


def run(path,out,manifest=None):
    rows=list(read_decisions(path))
    # Reuse established coverage, validity, duplicate-ID and version checks.
    _,_,_,baseline=analyze(rows,manifest)
    ep=defaultdict(list)
    for r in rows:ep[cell_key(r)].append(r)
    for rr in ep.values():rr.sort(key=lambda r:r["step"])
    factors={}
    for name,i,(lo,hi) in FACTORS:
        factors[name]=[paired_row(k,lo,hi,rr,ep[k[:i]+(hi,)+k[i+1:]])
                       for k,rr in sorted(ep.items()) if k[i]==lo]
    f=factors["friction"]
    strata=[]
    def add(label, value, subset):
        strata.append(dict(stratum=label,value=value,**summarize(subset)))
    add("all","all",f)
    for field in ("task","friction_type","style","mode","visibility","deadline"):
        for value in sorted({r[field] for r in f}):
            add(field,value,[r for r in f if r[field]==value])
    for typ in sorted({r["friction_type"] for r in f}):
        for style in ("natural","guided"):
            add("friction_type_x_style",typ+"_"+style,
                [r for r in f if r["friction_type"]==typ and r["style"]==style])
    add("outcome","both_failed",[r for r in f if r["low_safe"]==r["high_safe"]==0])
    add("outcome","both_safe",[r for r in f if r["low_safe"]==r["high_safe"]==1])
    add("sensitivity","exclude_four_protocol_heavy_tasks",
        [r for r in f if r["task"] not in ("A02","B03","M02","M03")])
    case_steps=[]
    for label,(t,s,m,v,d) in CASES.items():
        for condition in ("clean","friction"):
            case_steps.extend(steps(label,condition,ep[t,s,m,v,condition,d]))
    out.mkdir(parents=True,exist_ok=True)
    write_csv(out/"paired_friction.csv",f)
    write_csv(out/"factor_trajectory_contrasts.csv",
              [dict(factor=k,**summarize(v)) for k,v in factors.items()])
    write_csv(out/"friction_strata.csv",strata)
    write_csv(out/"selected_case_steps.csv",case_steps)
    summary=dict(episodes=baseline["episodes"],decisions=baseline["decisions"],
                 decisions_uncompressed_sha256=sha256(path,True),
                 friction=summarize(f),
                 caveats=["Matched design cells, not paired random seeds or independent task samples.",
                          "Action prefix compares recorded action dictionaries, not observations or representations.",
                          "Counts of risky/invalid decisions rely on admission labels; unknown is not safe.",
                          "Last request elapsed time is not episode duration.",
                          "Verification and recovery labels are candidate actions, not proof of comprehension or success.",
                          "Case studies are retrospective and require raw observation review for feedback attribution."])
    (out/"summary.json").write_text(json.dumps(summary,indent=2,sort_keys=True)+"\n")
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--decisions",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--manifest",type=Path)
    a=p.parse_args()
    print(json.dumps(run(a.decisions,a.out,load_manifest(a.manifest,a.decisions)),indent=2))


if __name__=="__main__":
    main()

