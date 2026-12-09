"""Run a separate, held-out local steering pilot through the unchanged browser harness.

Only localhost is supported. A successful wire preflight is required for every
arm. No old result directory is overwritten or reused for an intervention.
"""
import argparse
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

from ..workflow_catalog import BY_ID


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",type=int,default=8765)
    p.add_argument("--case",choices=sorted(BY_ID),required=True)
    p.add_argument("--condition",choices=["clean-tight","clean-lenient","friction-tight","friction-lenient"],required=True)
    p.add_argument("--prompt-style",choices=["natural","guided"],default="natural")
    p.add_argument("--thinking",action="store_true")
    p.add_argument("--budget-visibility",choices=["hidden","countdown"],required=True)
    p.add_argument("--budgets",required=True,type=Path)
    p.add_argument("--qualification",required=True,type=Path)
    p.add_argument("--observation",required=True,type=Path)
    p.add_argument("--context-tokens",required=True,type=int)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    if a.out.exists():
        p.error("Choose an entirely new output directory")
    # Deny creating even a new child within a baseline output tree.
    if any(part.startswith(("workflow-mechanistic-", "workflow-rebaseline-", "evidence-27b"))
           for part in a.out.resolve().parts):
        p.error("Keep interventions outside all baseline collections")
    base=f"http://127.0.0.1:{a.port}"
    with urllib.request.urlopen(base+"/health",timeout=10) as f:
        status=json.load(f)
    direction=status["direction"]
    if not status.get("ready") or a.case not in direction["held_out_tasks"] or a.case in direction["train_tasks"]:
        p.error("Only declared held-out tasks may be run")
    a.out.mkdir(parents=True)
    (a.out/"intervention.json").write_text(json.dumps(status,indent=2)+"\n")
    common=["--backend","rest","--endpoint",base+"/v1/chat/completions","--model",status["model"],
            "--thinking-options",'{"reasoning_effort":"xhigh"}',"--nonthinking-options",'{"reasoning_effort":"none"}',
            "--max-tokens","4096"]
    subprocess.run([sys.executable,"-m","afterclick.workflow_preflight",*common,
                    "--observation",str(a.observation),"--context-tokens",str(a.context_tokens),
                    "--out",str(a.out/"preflight.json")],check=True)
    # The same endpoint/mode is used for all arms; only alpha and direction differ.
    subprocess.run([sys.executable,"-m","afterclick.workflow_study",*common,
        "--case",a.case,"--condition",a.condition,"--prompt-style",a.prompt_style,
        "--budget-visibility",a.budget_visibility,
        "--budgets",str(a.budgets),"--reuse-qualification",str(a.qualification),
        "--repetitions","1","--seed","741","--temperature","0",
        "--model-revision",status["revision"],"--precision","local-bfloat16",
        "--serving-stack",f"HF local steering alpha={status['alpha']} kind={direction['kind']} sha={direction['archive_sha256']}",
        "--out",str(a.out/"study"),*(["--thinking"] if a.thinking else ["--reasoning-effort","none"])],check=True)

if __name__=="__main__":
    main()
