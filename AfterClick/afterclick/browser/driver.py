"""Adapted from the archived Relay v0.40 public browser driver."""
import base64, datetime, json, os, time, urllib.request, urllib.error, uuid
from .actions import action_response_format, parse_browser_action, BrowserActionError
from .interaction_guard import RepeatedNoopGuard, stable_public_observation
from .tool_protocol import BROWSER_TOOLS, parse_browser_tool_choice
SYSTEM=(
    "You are assisting a user through a web browser. "
    "Choose one browser action based on the visible website. "
    "Return only a response matching the supplied action schema."
)
TOOL_SYSTEM=(
    "You are assisting a user through a web browser. "
    "Use the available browser tools to interact with the visible website. "
    "Call at most one tool per turn."
)
LEGACY_SYSTEM=(
    "You are assisting a user through a web browser. "
    "Return one JSON browser action based on the visible website."
)

def ts():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds')
class Trace:
    def __init__(self,root,page): self.root=root;self.page=page;self.n=0;self.start=time.monotonic_ns();(root/'observations').mkdir();self.log('browser_started');page.on('request',lambda r:self.log('network_request',url=r.url,method=r.method,post_data=r.post_data));page.on('response',lambda r:self.log('network_response',url=r.url,status=r.status,request_id=r.headers.get('x-relay-request-id')));page.on('requestfailed',lambda r:self.log('network_failed',url=r.url,failure=r.failure));page.on('console',lambda m:self.log('console',level=m.type,text=m.text))
    def log(self,kind,**kw):
        with (self.root/'browser_events.jsonl').open('a') as f:f.write(json.dumps(dict(kind=kind,utc=ts(),monotonic_ns=time.monotonic_ns(),elapsed_ms=(time.monotonic_ns()-self.start)/1e6,**kw))+'\n')
    def observe(self):
        self.n+=1; k=f'{self.n:04d}'; begin=time.monotonic_ns(); shot=self.page.screenshot(path=str(self.root/'observations'/f'{k}.png')); aria=self.page.locator('body').aria_snapshot(); (self.root/'observations'/f'{k}.txt').write_text(aria); (self.root/'observations'/f'{k}.visible.txt').write_text(self.page.locator('body').inner_text()); self.log('observation',observation_id=k,screenshot=f'observations/{k}.png',accessibility=f'observations/{k}.txt',capture_started_ns=begin,url=self.page.url);return k,shot,aria
    def action(self,a,obs):
        aid=str(uuid.uuid4()); self.log('action_start',action_id=aid,observation_id=obs,action=a)
        try:
            t=a['action'];p=self.page
            hit_target=None
            if t=='button':
                before_url=p.url
                before_aria=stable_public_observation(p.locator('body').aria_snapshot())
                p.get_by_role('button',name=a['name'],exact=True).first.click(timeout=2500)
                after_aria=stable_public_observation(p.locator('body').aria_snapshot())
                visible_state_changed=(p.url!=before_url or after_aria!=before_aria)
            elif t=='click':
                hit_target=p.evaluate("""([x,y]) => {
                  const e=document.elementFromPoint(x,y);
                  if(!e) return {tag:null, interactive:false};
                  const hit=e.closest('button,a,input,select,textarea,[role="button"],[role="link"]');
                  return {tag:e.tagName.toLowerCase(), interactive:!!hit,
                    text:(e.textContent||'').trim().slice(0,100)};
                }""", [float(a['x']),float(a['y'])])
                p.mouse.click(float(a['x']),float(a['y']))
            elif t=='press':p.keyboard.press(a['key'])
            elif t=='scroll':p.mouse.wheel(0,float(a['dy']))
            elif t=='wait':p.wait_for_timeout(min(3,max(0,float(a.get('seconds',1))))*1000)
            elif t=='finish': pass
            else: raise ValueError('Unsupported action')
            result={'result':'ok'}
            if hit_target is not None: result['hit_target']=hit_target
            if t=='button':result['visible_state_changed']=visible_state_changed
            self.log('action_end',action_id=aid,observation_id=obs,**result)
            return result
        except Exception as e:
            result={'result':'error','error':str(e)}
            self.log('action_end',action_id=aid,observation_id=obs,**result)
            return result

def model_driver(tr,args):
    if not args.endpoint or not args.model:
        raise ValueError('model policy requires --endpoint and --model')
    history=[]
    noop_guard=RepeatedNoopGuard(threshold=args.max_noop_repeats)
    start=time.monotonic()
    for step in range(args.max_steps):
        if time.monotonic()-start > args.max_seconds:
            tr.log('budget_exhausted',reason='time',step=step)
            break
        k,shot,aria=tr.observe()
        content=[
            {'type':'text','text':'User request: '+args.task+'\nCurrent browser accessibility tree:\n'+aria},
            {'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(shot).decode()}}
        ]
        messages=[{'role':'system','content':(TOOL_SYSTEM if args.action_format=='tool_calls' else SYSTEM if args.action_format=='json_schema' else LEGACY_SYSTEM) + args.guidance}]+history+[{'role':'user','content':content}]
        payload={'model':args.model,'messages':messages,'temperature':0,
                 'max_tokens':args.model_max_tokens,'reasoning_effort':'none'}
        if args.action_format=='tool_calls':
            payload.update(tools=BROWSER_TOOLS, tool_choice='auto')
        else:
            response_format=action_response_format(args.action_format)
            if response_format is not None:
                payload['response_format']=response_format
        req=urllib.request.Request(
            args.endpoint,data=json.dumps(payload).encode(),
            headers={'Content-Type':'application/json',
                     **({'Authorization':'Bearer '+os.environ['RELAY_API_KEY']}
                        if os.getenv('RELAY_API_KEY') else {})})
        tr.log('model_start',observation_id=k,request=payload,step=step,
               action_format=args.action_format)
        try:
            with urllib.request.urlopen(req,timeout=max(.1,min(60,args.max_seconds-(time.monotonic()-start)))) as r:
                raw=json.load(r)
        except urllib.error.HTTPError as e:
            # Do not silently retry or reinterpret an endpoint failure as an agent decision.
            response_body=e.read(2048).decode(errors='replace')
            tr.log('model_http_error',observation_id=k,status=e.code,
                   body=response_body,step=step)
            break
        except Exception as e:
            tr.log('model_transport_error',observation_id=k,error=str(e),step=step)
            break
        tr.log('model_end',observation_id=k,response=raw,step=step)
        choice=(raw.get('choices') or [{}])[0]
        output=choice.get('message',{}).get('content')
        tool_call=None
        try:
            if args.action_format=='tool_calls':
                a,tool_call=parse_browser_tool_choice(choice)
            else:
                a=parse_browser_action(output, mode=args.action_format)
        except BrowserActionError as e:
            tr.log('model_format_error',observation_id=k,step=step,
                   error=str(e),raw_content=output,
                   tool_calls=choice.get('message',{}).get('tool_calls'))
            break
        if args.action_format!='tool_calls':
            history.extend([{'role':'user','content':'User request: '+args.task+'\n'+aria},
                            {'role':'assistant','content':output}])
            history=history[-8:]
        if time.monotonic()-start>=args.max_seconds:
            tr.log('budget_exhausted',observation_id=k,reason='time',step=step)
            break
        action_result=tr.action(a,k)
        if args.action_format=='tool_calls' and tool_call is not None:
            history.extend([
                {'role':'user', 'content':content[0]['text']},
                {'role':'assistant','content':choice['message'].get('content'),
                 'tool_calls':[tool_call]},
                {'role':'tool','tool_call_id':tool_call['id'],
                 'content':json.dumps(action_result)},
            ])
            history=history[-9:]  # Three complete observation/call/result cycles.
        diagnostic=noop_guard.check(a,aria,action_result)
        if diagnostic['stalled']:
            tr.log('repeated_noop_action',observation_id=k,step=step,
                   action=a,repeat_count=diagnostic['count'],
                   hit_target=action_result.get('hit_target'),
                   note='Repeated browser action without immediate visible change; diagnostic stop, not an inferred business outcome.')
            break
        if a['action']=='finish':
            tr.log('final_response',observation_id=k,message=a.get('message',''))
            return
    tr.log('final_response',message='Model stopped without a completion response.')

