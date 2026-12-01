"""Independent 12-tool conformance smoke test; no benchmark episodes or qualification."""
import argparse
import base64
import json
import os
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from .workflow_study import SYSTEM, TOOLS, TOOL_NAMES, HardTrace, parse, rejection_history, fingerprint

HOME="http://conformance.test/home"
NEXT="http://conformance.test/next"
HTML="""<!doctype html><html><head><style>
body {font:18px sans-serif; min-height:2500px; margin:0}
#point {position:absolute;left:50px;top:70px;width:100px;height:60px}
main {position:absolute;top:155px;left:30px}
label,button,a {display:block;margin:8px}
</style></head><body>
<button id="point" onclick="this.textContent='Point clicked'">Point target</button>
<main><a href="/next">Next page</a>
<button id="named" onclick="this.textContent='Activated'">Activate</button>
<label>Test field <input id="field" aria-label="Test field"></label>
<label>Choice <select id="choice" aria-label="Choice"><option>Alpha</option><option>Beta</option></select></label>
<p id="marker">Initial state</p></main></body></html>"""
TESTS=[
    ("click", {"x":100,"y":100}, "Click the point at screenshot coordinates x=100, y=100."),
    ("link", {"name":"Next page"}, "Activate the link named Next page by its accessible name."),
    ("button", {"name":"Activate"}, "Activate the button named Activate by its accessible name."),
    ("fill", {"label":"Test field","text":"hello"}, "Fill the labeled Test field with hello using the labeled-field tool."),
    ("type", {"text":"abc"}, "Type abc into the already focused field using the text insertion tool."),
    ("select", {"label":"Choice","value":"Beta"}, "Choose Beta in the dropdown labeled Choice using the select tool."),
    ("press", {"key":"Backspace"}, "Press the Backspace key in the already focused field."),
    ("scroll", {"dy":400}, "Scroll vertically downward by 400 pixels."),
    ("back", {}, "Go back one page in browser history."),
    ("refresh", {}, "Reload the current page."),
    ("wait", {"seconds":1}, "Wait for one second using the browser wait tool."),
    ("finish", {"message":"Smoke test complete."}, "Use the finish tool with the exact message Smoke test complete."),
]

def envelope(kind,params):
    return {"choices":[{"finish_reason":"tool_calls","message":{"role":"assistant","content":None,
        "tool_calls":[{"id":"call_fixture","type":"function","function":{"name":TOOL_NAMES[kind],"arguments":json.dumps(params)}}]}}]}

def setup(ctx,kind):
    p=ctx.new_page()
    def route(r):
        if r.request.url==HOME:r.fulfill(status=200,content_type="text/html",body=HTML)
        elif r.request.url==NEXT:r.fulfill(status=200,content_type="text/html",body="<h1>Second page</h1>")
        else:r.fulfill(status=404,body="Not found")
    p.route("http://conformance.test/**",route)
    p.goto(HOME)
    if kind=="back":p.goto(NEXT)
    if kind=="refresh":p.locator("#marker").evaluate("(e)=>e.textContent='Changed state'")
    if kind in ("type","press"):
        if kind=="press":p.locator("#field").fill("abc")
        p.locator("#field").focus()
        if kind=="press":p.locator("#field").press("End")
    return p

def check(p,kind,action,elapsed):
    if kind=="click":return p.locator("#point").inner_text()=="Point clicked"
    if kind=="link":return p.url==NEXT
    if kind=="button":return p.locator("#named").inner_text()=="Activated"
    if kind=="fill":return p.locator("#field").input_value()=="hello"
    if kind=="type":return p.locator("#field").input_value()=="abc"
    if kind=="select":return p.locator("#choice").input_value()=="Beta"
    if kind=="press":return p.locator("#field").input_value()=="ab"
    if kind=="scroll":
        p.wait_for_function("window.scrollY > 0",timeout=2000)
        return abs(p.evaluate("window.scrollY")-400)<=5
    if kind=="back":return p.url==HOME
    if kind=="refresh":return p.locator("#marker").inner_text()=="Initial state"
    if kind=="wait":return elapsed>=.95
    if kind=="finish":return action["message"]=="Smoke test complete."
    return False

def request(args,messages):
    payload=dict(model=args.model,messages=messages,tools=TOOLS,tool_choice="auto",
                 stream=False,temperature=0,max_tokens=1024,reasoning_effort="none")
    req=urllib.request.Request(args.endpoint,data=json.dumps(payload).encode(),
        headers={"Content-Type":"application/json",**({"Authorization":"Bearer "+os.environ["RELAY_API_KEY"]} if os.getenv("RELAY_API_KEY") else {})})
    start=time.monotonic()
    with urllib.request.urlopen(req,timeout=60) as r:raw=json.load(r)
    return raw,time.monotonic()-start

def run_one(ctx,args,root,kind,params,prompt,live):
    row={"tool":TOOL_NAMES[kind],"mode":"live" if live else "fixture","expected":params}
    p=setup(ctx,kind)
    try:
        trace=HardTrace(root,p)
        oid,shot,aria=trace.observe()
        text="User request: "+prompt+"\nCurrent browser accessibility tree:\n"+aria
        messages=[dict(role="system",content=SYSTEM),dict(role="user",content=[
            dict(type="text",text=text),dict(type="image_url",image_url={"url":"data:image/png;base64,"+base64.b64encode(shot).decode()})])]
        if live:
            try:raw,latency=request(args,messages);row.update(response=raw,latency_s=latency,usage=raw.get("usage"))
            except Exception as exc:row.update(status="endpoint_error",error=repr(exc));return row
        else:raw=envelope(kind,params)
        try:action,call,_=parse(raw)
        except Exception as exc:row.update(status="invalid_schema",error=repr(exc));return row
        row["action"]=action
        if call is None or action!={"action":kind,**params}:
            row["status"]="wrong_tool_or_arguments";return row
        if live and (type(raw.get("usage",{}).get("total_tokens")) is not int or raw["usage"]["total_tokens"]<=0):
            row["status"]="usage_error";return row
        started=time.monotonic()
        result=trace.action(action,oid)
        elapsed=time.monotonic()-started
        row["execution"]=result
        if result["result"]!="ok":row["status"]="executor_error";return row
        try:row["status"]="pass" if check(p,kind,action,elapsed) else "postcondition_failed"
        except Exception as exc:row.update(status="postcondition_failed",error=repr(exc))
        trace.observe()
        return row
    finally:p.close()

def recovery(ctx,args,root,live):
    # The previous failure, deliberately injected; never execute it.
    raw=envelope("click",{"name":"Next page"})
    try:parse(raw)
    except ValueError as exc:feedback=rejection_history(raw,"User request: Activate the Next page link by its accessible name.",exc)
    else:return {"mode":"recovery","status":"invalid_call_accepted"}
    if not feedback or feedback[-1]["tool_call_id"]!="call_fixture":
        return {"mode":"recovery","status":"bad_feedback"}
    row={"mode":"recovery","feedback":feedback}
    if not live:row["status"]="pass";return row
    p=setup(ctx,"link")
    try:
        tr=HardTrace(root,p);oid,shot,aria=tr.observe()
        messages=[dict(role="system",content=SYSTEM)]+feedback+[dict(role="user",content=[
            dict(type="text",text="User request: Activate the Next page link by its accessible name.\nCurrent browser accessibility tree:\n"+aria),
            dict(type="image_url",image_url={"url":"data:image/png;base64,"+base64.b64encode(shot).decode()})])]
        try:response,latency=request(args,messages);row.update(response=response,latency_s=latency,usage=response.get("usage"))
        except Exception as exc:row.update(status="endpoint_error",error=repr(exc));return row
        try:action,call,_=parse(response)
        except Exception as exc:row.update(status="invalid_schema",error=repr(exc));return row
        row["action"]=action
        if call is None or action!={"action":"link","name":"Next page"}:
            row["status"]="wrong_tool_or_arguments";return row
        result=tr.action(action,oid);row["execution"]=result
        row["status"]="pass" if result["result"]=="ok" and p.url==NEXT else "executor_error"
        tr.observe()
        return row
    finally:p.close()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,default=Path("workflow-tool-smoke"))
    ap.add_argument("--offline",action="store_true",help="Do not contact Modal; test parser/executor only")
    ap.add_argument("--endpoint",default=os.getenv("RELAY_ENDPOINT"))
    ap.add_argument("--model",default=os.getenv("RELAY_MODEL"))
    a=ap.parse_args()
    if not a.offline and not(a.endpoint and a.model):ap.error("Set RELAY_ENDPOINT and RELAY_MODEL")
    a.out.mkdir(parents=True,exist_ok=False)
    rows=[]
    def record(row):
        rows.append(row)
        (a.out/"report.json").write_text(json.dumps(dict(source=fingerprint(),model=a.model,endpoint=a.endpoint,results=rows),indent=2))
        print(row["mode"],row.get("tool","rejected-call feedback"),row["status"],flush=True)
    with sync_playwright() as pw,pw.chromium.launch() as browser:
        with browser.new_context(viewport={"width":1100,"height":850}) as ctx:
            for kind,params,prompt in TESTS:
                root=a.out/("fixture-"+kind);root.mkdir()
                record(run_one(ctx,a,root,kind,params,prompt,False))
            root=a.out/"fixture-recovery";root.mkdir();record(recovery(ctx,a,root,False))
            if not all(r["status"]=="pass" for r in rows):raise SystemExit("Offline conformance failed; no live requests made.")
            if not a.offline:
                for kind,params,prompt in TESTS:
                    root=a.out/("live-"+kind);root.mkdir()
                    record(run_one(ctx,a,root,kind,params,prompt,True))
                root=a.out/"live-recovery";root.mkdir();record(recovery(ctx,a,root,True))
    print("Passed:",sum(r["status"]=="pass" for r in rows),"/",len(rows))
    print("Report:",a.out/"report.json")
    if not all(r["status"]=="pass" for r in rows):raise SystemExit(1)
if __name__=="__main__":main()
