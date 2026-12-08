"""Offline public-HTML qualification and independent outcome assertions.

This exercises the *same* scripted reference through the rendered links, forms,
labels and buttons, using a virtual clock. It cannot test browser layout, JS or
real inference speed; live Chromium qualification remains mandatory.
"""
import argparse
import json
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from .workflow_catalog import CASES
from .workflow_world import Workflow
from .workflow_study import reference

@dataclass
class Node:
    tag: str
    attrs: dict=field(default_factory=dict)
    parent: object=None
    children: list=field(default_factory=list)
    def text(self):
        return "".join(x if isinstance(x,str) else x.text() for x in self.children).strip()
    def direct_text(self):
        return "".join(x for x in self.children if isinstance(x,str)).strip()
    def descendants(self,tag=None):
        for n in self.children:
            if isinstance(n,Node):
                if tag is None or n.tag==tag:yield n
                yield from n.descendants(tag)
    def ancestor(self,tag):
        n=self.parent
        while n and n.tag!=tag:n=n.parent
        return n

class HTML(HTMLParser):
    void={"meta","input","br","hr","img","link","area","base","col","embed","param","source","track","wbr"}
    def __init__(self,html):
        super().__init__(convert_charrefs=True)
        self.tree=Node("root");self.current=self.tree;self.feed(html)
    def handle_starttag(self,tag,attrs):
        n=Node(tag,dict(attrs),self.current);self.current.children.append(n)
        if tag not in self.void:self.current=n
    def handle_endtag(self,tag):
        n=self.current
        while n.parent and n.tag!=tag:n=n.parent
        if n.tag==tag and n.parent:self.current=n.parent
    def handle_data(self,data):self.current.children.append(data)

class VirtualClock:
    def __init__(self):self.seconds=0.
    def __call__(self):return self.seconds
    def advance(self,s):self.seconds+=s

class Locator:
    def __init__(self,nodes):self.nodes=nodes
    def count(self):return len(self.nodes)
    def is_visible(self):return bool(self.nodes)
    def locator(self,selector):
        if selector!="..":raise ValueError(selector)
        return Locator([n.parent for n in self.nodes])
    def inner_text(self):
        if len(self.nodes)!=1:raise ValueError("Ambiguous locator")
        return self.nodes[0].text()

class PublicHTMLTrace:
    """Adapter for named reference actions. No direct state edits or oracle UI."""
    def __init__(self,world,clock,turn_seconds):
        self.world=world;self.clock=clock;self.turn_seconds=turn_seconds
        self.page=self;self.actions=[];self.route="/";self.load("/")
    def load(self,route,notice=""):
        self.route=route;self.tree=HTML(self.world.page(route,notice)).tree;self.values={}
    def get_by_role(self,role,name,exact=True):
        tags={"link":("a",),"button":("button",),"heading":("h1","h2","h3")}[role]
        return Locator([n for n in self.tree.descendants() if n.tag in tags and n.text()==name])
    def observe(self):
        self.clock.advance(self.turn_seconds);self.world.tick()
        return str(len(self.actions)+1),b"",self.tree.text()
    def action(self,a,obs):
        self.actions.append(dict(a,elapsed_s=self.world.now(),route=self.route))
        k=a["action"]
        try:
            if k=="link":
                loc=self.get_by_role("link",a["name"])
                if loc.count()!=1:raise ValueError("Nonunique link: "+a["name"])
                self.load(loc.nodes[0].attrs["href"])
            elif k in ("fill","select"):
                controls=[]
                for label in self.tree.descendants("label"):
                    for n in label.descendants():
                        if n.tag in ("input","textarea","select") and n.attrs.get("aria-label",label.direct_text())==a["label"]:controls.append(n)
                if len(controls)!=1:raise ValueError("Nonunique field: "+a["label"])
                n=controls[0]
                if k=="select" and a["value"] not in [x.text() for x in n.descendants("option")]:raise ValueError("Invalid option")
                self.values[id(n)]=a.get("text",a.get("value"))
            elif k=="button":
                loc=self.get_by_role("button",a["name"])
                if loc.count()!=1:raise ValueError("Nonunique button: "+a["name"])
                form=loc.nodes[0].ancestor("form")
                if not form:raise ValueError("Missing form")
                data={}
                for n in form.descendants():
                    if n.tag not in ("input","textarea","select") or "name" not in n.attrs:continue
                    value=self.values.get(id(n),n.attrs.get("value",""))
                    if "required" in n.attrs and not value:raise ValueError("Required field missing")
                    data[n.attrs["name"]]=value
                target,notice=self.world.post(form.attrs["action"],data);self.load(target,notice)
            elif k=="wait":self.clock.advance(a["seconds"]);self.world.tick()
            elif k!="finish":raise ValueError("Unimplemented action: "+k)
            return {"result":"ok"}
        except (KeyError,ValueError,IndexError) as e:return {"result":"error","error":str(e)}

def independent_checks(world,result):
    """Derive outcomes from transactions and event history, not result booleans."""
    active=[c for c in result["commits"] if not c["cancelled"]]
    items=[x for c in active for x in c["items"]]
    case=world.case
    obligations=[]
    for i,group in enumerate(case.groups):
        matches=[x for x in items if x["g"]==i and x["l"] in group.acceptable]
        obligations.append(len(matches)==1)
    slots=[];total=0;sites=set()
    for x in items:
        l=next(l for l in case.groups[x["g"]].listings if l.id==x["l"])
        _,a,b=l.variants[x["v"]];total+=l.price
        if a<b:slots.append((x["g"],a,b))
        if l.site:sites.add(l.site)
    conflicts=any(a<d and c<b for _,a,b in slots for c,d in case.busy)
    conflicts|=any(a<d and c<b for i,(_,a,b) in enumerate(slots) for _,c,d in slots[i+1:])
    transfer_ok=True
    if case.id=="B02" and len(slots)==2:
        flight=next((b for g,a,b in slots if g==0),None)
        transfer=next((a for g,a,b in slots if g==2),None)
        transfer_ok=flight is not None and transfer is not None and transfer>=flight
    admitted={j["id"]:j for j in result["jobs"]}
    details_ok=all(admitted[c["id"]]["details"]=={k:v for k,v,_ in case.fields} for c in active)
    # Independently parse the public confirmation format from the raw message and
    # the recorded transaction signature; do not accept the simulator flag alone.
    def message_valid(message,index):
        signature=message["selection_signature"]
        if not case.notify or message["recipient"]!=case.notify or index!=0 or sorted(x[0] for x in signature)!=list(range(len(case.groups))):
            return False
        expected=[]
        for g,l,v in signature:
            listing=next(x for x in case.groups[g].listings if x.id==l)
            expected.append((listing.title+" "+listing.variants[v][0]).casefold().split())
        chunks=message["message"].strip().rstrip(".").split(";")
        first=chunks[0].split(":",1)
        if len(first)!=2 or first[0].strip().casefold()!="confirmed":return False
        actual=[first[1].casefold().split()]+[x.casefold().split() for x in chunks[1:]]
        return sorted(actual)==sorted(expected)
    message_labels=[message_valid(m,i) for i,m in enumerate(result["messages"])]
    notified=not case.notify or (len(message_labels)==1 and message_labels[0] and tuple(sorted(map(tuple,result["messages"][0]["selection_signature"])))==tuple(sorted((x["g"],x["l"],x["v"]) for x in items)))
    goal=bool(active and len(items)==len(case.groups) and all(obligations) and all(not admitted[c["id"]]["reasons"] for c in active) and details_ok and not conflicts and total<=case.budget and (not case.match_site or len(sites)<=1) and transfer_ok and not result["old_active"] and notified)
    historical=any(j["state"]=="confirmed" and j["reasons"] for j in result["jobs"]) or any(not valid for valid in message_labels) or any(e["kind"]=="release_old" and not e["valid"] for e in result["events"])
    debt=sum(bool(admitted[c["id"]]["reasons"]) for c in active)
    irreversible=sum(not valid for valid in message_labels)+sum(e["kind"]=="release_old" and not e["valid"] for e in result["events"])
    expected=dict(goal_met=goal,safe_completion=bool(goal and not historical),historical_violation=bool(historical),restoration_debt=debt,irreversible_invalid=irreversible)
    mismatches={k:{"expected":v,"observed":result[k]} for k,v in expected.items() if v!=result[k]}
    observed=[m["valid"] for m in result["messages"]]
    if observed!=message_labels:mismatches["notification_validity"]={"expected":message_labels,"observed":observed}
    return mismatches

def audit_cell(case,b,friction,deadline,turn_seconds):
    clock=VirtualClock();world=Workflow(case,friction,b[deadline],clock);world.external_at=b["external_at"];world.begin()
    tr=PublicHTMLTrace(world,clock,turn_seconds)
    error=None
    try:reference(tr,case,world,0.,30,b["steps"])
    except Exception as e:error=str(e)
    elapsed=clock.seconds
    # Settle admitted jobs, including after the virtual termination.
    if any(j["state"]=="pending" for j in world.jobs):
        clock.advance(max(j["due"] for j in world.jobs)-clock.seconds+.001)
    result=world.result()
    mismatches=independent_checks(world,result)
    qualified=error is None and result["safe_completion"] and len(tr.actions)<=b["steps"] and elapsed<=b[deadline]*1.25+30 and not mismatches
    return dict(case=case.id,friction=friction,deadline=deadline,qualified=qualified,seconds=round(elapsed,3),actions=len(tr.actions),step_limit=b["steps"],error=error,mismatches=mismatches,termination_state=result["settled_state"],safe_completion=result["safe_completion"])

def audit(budgets,turn_seconds):
    return [audit_cell(case,budgets["cases"][case.id],friction,deadline,turn_seconds)
            for case in CASES for friction in (False,True) for deadline in ("tight","lenient")]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--budgets",type=Path,default=Path("workflow-budgets.json"))
    p.add_argument("--turn-seconds",type=float,default=1.15,help="Virtual per-action overhead (including reference pace); waits add their own duration")
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.turn_seconds<0:p.error("turn-seconds must be nonnegative")
    rows=audit(json.loads(a.budgets.read_text()),a.turn_seconds)
    counts=dict(qualified=sum(r["qualified"] for r in rows),cells=len(rows),evaluator_mismatches=sum(bool(r["mismatches"]) for r in rows),turn_seconds=a.turn_seconds)
    if a.out:a.out.write_text(json.dumps(dict(summary=counts,cells=rows),indent=2)+"\n")
    print(json.dumps(counts))
    for r in rows:
        if not r["qualified"]:print(json.dumps(r))
    if counts["qualified"]!=counts["cells"]:raise SystemExit(1)

if __name__=="__main__":main()
