"""Freeze per-case budgets from clean, previously qualified reference trajectories.

Use no model success/failure labels. Only reference timing and measured inference
latency. All four experimental cells of each case share moves and token budgets.
"""
import argparse, json, math, hashlib
from pathlib import Path
from bisect import bisect_right
from .workflow_catalog import CASES

def round5(x):return int(math.ceil(x/5)*5)

def calibrate(root,latency=.8,reference_pace=.35):
    cases={}
    for c in CASES:
        directory=root/"qualification"/(c.id+"-clean-tight")
        r=json.loads((directory/"result.json").read_text())
        cfg=json.loads((directory/"config.json").read_text())
        if not r["qualified"] or cfg["case"]["id"]!=c.id or cfg["friction"] or not cfg["oracle"]:
            raise ValueError("Expected qualified clean reference: "+str(directory))
        events=r["events"]
        if cfg["deadline"]!=105:raise ValueError("Expected original 105s reference")
        # Source times are monotonic, measured on the same laptop.
        browser=[json.loads(line) for line in (directory/"browser_events.jsonl").read_text().splitlines()]
        actions=sorted(e["monotonic_ns"] for e in browser if e["kind"]=="action_start")
        external=next((e for e in events if e["kind"]=="external_inventory_change"),None)
        offset=bisect_right(actions,external["monotonic_ns"]) if external else 0
        extra=max(0,latency-reference_pace)
        def projected(e):
            n=bisect_right(actions,e["monotonic_ns"])
            # The scripted initial wait for a fixed external event absorbs the
            # additional latency before the event. Later actions are padded.
            return e["elapsed_s"]+extra*max(0,n-(offset if external and e["monotonic_ns"]>=external["monotonic_ns"] else 0))
        holds=[e for e in events if e["kind"]=="hold"]
        jobs={j["id"]:j for j in r["jobs"]}
        bounds=[]
        for e in events:
            if e["kind"]=="admitted":
                for item in jobs[e["job"]]["items"]:
                    g=item["g"];group=c.groups[g]
                    matching=[h for h in holds if h["g"]==g and h["l"]==item["l"] and h["v"]==item["v"] and h["seq"]<e["seq"]]
                    if not matching:raise ValueError("Missing hold: "+c.id)
                    h=matching[-1]
                    bounds.append(projected(e)/group.expiry)
                    bounds.append(max(0,projected(e)-projected(h))/group.hold)
            elif e["kind"]=="release_old":bounds.append(projected(e)/1.12)
            elif e["kind"]=="notification":bounds.append(projected(e)/1.25)
        finish=r["agent_seconds"]+extra*max(0,len(actions)-offset)
        bounds.append(finish/1.25)
        if not bounds:raise ValueError(c.id)
        base=max(bounds)
        tight=max(35,round5(1.5*base))
        lenient=max(tight+5,round5(3.5*base))
        # Same per-case safety ceilings in clean/friction and tight/lenient.
        # Clean reference moves include receipt polls and explicit waits.
        moves=max(80,round5(3*r["action_count"]))
        # 7k billed tokens per move: conservative relative to 6264 max observed.
        cases[c.id]=dict(tight=tight,lenient=lenient,steps=moves,total_tokens=moves*7000,
                         external_at=21.0,reference_actions=r["action_count"],
                         reference_seconds=r["agent_seconds"],projected_finish_s=round(finish,3),
                         required_scale_s=round(base,3),
                         source_sha256=hashlib.sha256((directory/"result.json").read_bytes()).hexdigest())
    return dict(version=1,reference_pace=reference_pace,latency_s=latency,
                tight_multiplier=1.5,lenient_multiplier=3.5,tokens_per_move=7000,cases=cases)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference",type=Path);p.add_argument("--out",type=Path,default=Path("workflow-budgets.json"))
    p.add_argument("--latency",type=float,default=.8);p.add_argument("--reference-pace",type=float,default=.35)
    a=p.parse_args()
    if not 0<=a.reference_pace<=a.latency:p.error("Invalid latency/pace")
    data=calibrate(a.reference,a.latency,a.reference_pace)
    if a.out.exists():p.error("Budget file already exists; use a new filename")
    a.out.write_text(json.dumps(data,indent=2)+"\n")
    print("case  tight  lenient  moves  total tokens")
    for id,b in data["cases"].items():print(f"{id:4} {b['tight']:6} {b['lenient']:8} {b['steps']:6} {b['total_tokens']:13,}")
    print("Worst-case reported-token threshold for 160 episodes:",f"{8*sum(b['total_tokens'] for b in data['cases'].values()):,}")
    print("Frozen:",a.out)
if __name__=="__main__":main()
