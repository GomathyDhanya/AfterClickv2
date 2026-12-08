"""Explicit, paid endpoint compatibility probe using a real captured observation.

Four chat-completion requests: short and eight-turn history, both reasoning
modes. This validates the wire contract, not model ability or proof that a
provider honors the reasoning setting. Never invoked by a plan or unit test.
"""
import argparse
import base64
import json
import os
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from .workflow_study import SYSTEM, TOOLS, TOOL_NAMES, user_prompt, parse, parse_reasoning_options, reasoning_options

from .workflow_catalog import CASES
from . import tinker_backend

def payload(model_name,options,shot,aria,link,history_length,max_tokens):
    task=f"Compatibility check only. Call the browser link tool exactly once with the visible link name {link!r}. Do not finish yet."
    text="User request: "+task+"\nCurrent browser accessibility tree:\n"+aria
    messages=[dict(role="system",content=SYSTEM)]
    for i in range(history_length):
        call=dict(id=f"probe-{i}",type="function",function=dict(name=TOOL_NAMES["refresh"],arguments="{}"))
        messages.extend([dict(role="user",content=text),dict(role="assistant",content=None,tool_calls=[call]),dict(role="tool",tool_call_id=call["id"],content='{"result":"ok"}')])
    sample=max((user_prompt(c,"guided") for c in CASES),key=len)
    text="Context-size sample only (do not carry out this example):\n"+sample+"\n\nActual user request: "+task+"\nCurrent browser accessibility tree:\n"+aria
    messages.append(dict(role="user",content=[dict(type="text",text=text),dict(type="image_url",image_url=dict(url="data:image/png;base64,"+base64.b64encode(shot).decode()))]))
    return dict(model=model_name,messages=messages,tools=TOOLS,tool_choice="auto",stream=False,temperature=0,max_tokens=max_tokens,**options)

def validate_response(raw,link,context_tokens,max_tokens):
    action,_,_=parse(raw)
    if action!=dict(action="link",name=link):raise ValueError(f"Expected exact named link action, got {action}")
    u=raw.get("usage")
    if not isinstance(u,dict):raise ValueError("Missing usage")
    for k in ("prompt_tokens","completion_tokens","total_tokens"):
        if type(u.get(k)) is not int or u[k]<=0:raise ValueError(f"Missing or invalid usage.{k}")
    if u["total_tokens"]!=u["prompt_tokens"]+u["completion_tokens"]:raise ValueError("Usage totals inconsistent")
    if u["prompt_tokens"]+max_tokens>context_tokens:raise ValueError("Requested output plus measured input exceeds declared context")
    details=u.get("completion_tokens_details") or {}
    return dict(usage=u,reasoning_tokens=details.get("reasoning_tokens"),returned_model=raw.get("model"),context_headroom=context_tokens-u["prompt_tokens"]-max_tokens)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--observation",type=Path,required=True,help="Real .png from a browser trace; matching .txt required")
    p.add_argument("--link",default="My profile",help="Exact link visible in observation")
    p.add_argument("--backend",choices=["rest","tinker"],default=os.getenv("RELAY_BACKEND","rest"))
    p.add_argument("--endpoint",default=os.getenv("RELAY_ENDPOINT"));p.add_argument("--model",default=os.getenv("RELAY_MODEL"))
    p.add_argument("--context-tokens",type=int,required=True,help="Actual configured model context length, not advertised maximum")
    p.add_argument("--max-tokens",type=int,default=4096)
    p.add_argument("--thinking-options",type=parse_reasoning_options,default=os.getenv("RELAY_THINKING_OPTIONS"))
    p.add_argument("--nonthinking-options",type=parse_reasoning_options,default=os.getenv("RELAY_NONTHINKING_OPTIONS"))
    p.add_argument("--out",type=Path,default=Path("preflight.json"))
    a=p.parse_args()
    if not a.model or (a.backend=="rest" and not a.endpoint):p.error("Set RELAY_MODEL and (for REST) RELAY_ENDPOINT")
    if a.backend=="tinker":
        try:expected=tinker_backend.context_size(a.model)
        except ValueError as e:p.error(str(e))
        if a.context_tokens!=expected:p.error(f"Use --context-tokens {expected} for this Tinker model")
        if a.thinking_options is not None or a.nonthinking_options is not None:p.error("Unset custom REST reasoning options for Tinker")
    if a.context_tokens<=a.max_tokens or a.max_tokens<1:p.error("Invalid context/output limits")
    if (a.thinking_options is None)!=(a.nonthinking_options is None):p.error("Specify both reasoning option objects")
    shot=a.observation.read_bytes();aria=a.observation.with_suffix(".txt").read_text()
    if not shot.startswith(b"\x89PNG\r\n\x1a\n"):p.error("Observation must be a PNG")
    if a.link not in aria:p.error("Link must be present in the captured accessibility tree")
    profiles={mode:reasoning_options(SimpleNamespace(backend=a.backend,thinking=mode,thinking_options=a.thinking_options,nonthinking_options=a.nonthinking_options,reasoning_effort="none")) for mode in (False,True)}
    if profiles[False]==profiles[True]:p.error("Thinking and nonthinking options must differ")
    backend=tinker_backend.get_backend(a.model) if a.backend=="tinker" else None
    rows=[]
    for mode,options in profiles.items():
        for history in (0,8):
            row=dict(thinking=mode,reasoning_options=options,history_turns=history)
            started=time.monotonic()
            try:
                data=payload(a.model,options,shot,aria,a.link,history,a.max_tokens)
                if backend:
                    raw=backend.complete(data,90)
                    reasoning=raw["choices"][0]["message"].get("reasoning_content") or ""
                    row.update(renderer=raw["tinker"]["renderer"],reasoning_observed=bool(reasoning.strip()))
                    if not mode and reasoning.strip():raise ValueError("Reasoning emitted in nonthinking mode")
                else:
                    request=urllib.request.Request(a.endpoint,data=json.dumps(data).encode(),headers={"Content-Type":"application/json",**({"Authorization":"Bearer "+os.environ["RELAY_API_KEY"]} if os.getenv("RELAY_API_KEY") else {})})
                    with urllib.request.urlopen(request,timeout=90) as response:raw=json.load(response)
                row.update(validate_response(raw,a.link,a.context_tokens,a.max_tokens),passed=True)
            except Exception as e:row.update(passed=False,error=str(e))
            row["latency_s"]=round(time.monotonic()-started,3);rows.append(row)
            print(json.dumps(row),flush=True)
    report=dict(backend=a.backend,sdk_versions=tinker_backend.sdk_versions() if backend else None,model=a.model,context_tokens=a.context_tokens,observation=str(a.observation),passes=sum(r["passed"] for r in rows),probes=rows,reasoning_modes_verified=False,note="Passing separate API option objects is not evidence the provider honored reasoning modes. Check engine logs and checkpoint settings; observed latencies are limited samples.")
    a.out.write_text(json.dumps(report,indent=2)+"\n")
    if report["passes"]!=4:raise SystemExit(1)

if __name__=="__main__":main()
