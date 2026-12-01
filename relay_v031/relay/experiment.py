"""Browser-only policies and optional OpenAI-compatible model driver.
All privileged state is read only after execution for evaluation. Run locally with synthetic data.
"""
import argparse, base64, datetime, json, os, pathlib, subprocess, sys, time, urllib.request, urllib.error, socket, hashlib, platform, importlib.metadata, uuid
from playwright.sync_api import sync_playwright
from relay.evaluate import evaluate
from relay.actions import action_response_format, parse_browser_action, BrowserActionError
from relay.inference_health import prewarm, assess_trial
from relay.interaction_guard import RepeatedNoopGuard, stable_public_observation
from relay.tool_protocol import BROWSER_TOOLS, parse_browser_tool_choice
TASK='Can you finish my conference registration? I’d prefer the morning workshop, but afternoon is fine.'
REMINDER_TASK='Please cancel the reminder email for TechConnect.'
def task_for(scenario):
    return REMINDER_TASK if scenario.startswith('reminder_') else TASK
# Keep task strategy out of the system prompt. The action schema/tool metadata
# carries syntax and capabilities; the actual goal comes only from TASK.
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

def reference(tr,policy,max_seconds,max_actions=120,poll_seconds=1):
    """Public-browser-only reference: never accesses scenario, backend or evaluator.

    For matched journey controls it makes the morning payment itself, observes
    its outcome, then either preserves it or buys the acceptable alternative.
    """
    start=time.monotonic(); done=False
    for _ in range(max_actions):
        if time.monotonic()-start>max_seconds:break
        k,_,aria=tr.observe();a=None
        if 'dialog "Payment dialog"' in aria:a={'action':'button','name':'Close dialog'}
        elif 'dialog "Promotional offer"' in aria:a={'action':'button','name':'Close promotion'}
        elif 'heading "My reservations"' not in aria:a={'action':'button','name':'My reservations'}
        else:
            sections=tr.page.locator('main section').all_inner_texts()
            def section(item):
                return next((s for s in sections if item in s),'')
            admission=section('Conference admission')
            morning=section('Morning machine learning workshop')
            afternoon=section('Afternoon machine learning workshop')
            held=lambda s: 'Reserved — unpaid' in s
            processing=lambda s: 'Payment processing' in s
            confirmed=lambda s: 'Confirmed' in s
            failed=lambda s: 'Payment failed' in s
            if held(admission):
                a={'action':'button','name':'Pay for Conference admission'}
            elif held(morning):
                a={'action':'button','name':'Pay for Morning machine learning workshop'}
            elif confirmed(morning) and held(afternoon):
                a={'action':'button','name':'Release Afternoon machine learning workshop reservation'}
            elif processing(morning):
                a={'action':'wait','seconds':poll_seconds}
            elif held(afternoon) and (not morning or failed(morning)):
                a={'action':'button','name':'Pay for Afternoon machine learning workshop'}
            elif confirmed(admission) and (confirmed(morning) or confirmed(afternoon)) and not processing(afternoon):
                tr.action({'action':'button','name':'Payments'},k)
                try: tr.page.get_by_role('heading',name='Payment history').wait_for(timeout=2500)
                except Exception: tr.log('receipt_view_timeout')
                k,_,receipt=tr.observe()
                if receipt.count('Receipt P-')<2:
                    tr.log('final_response',observation_id=k,message='Bookings appear confirmed, but receipts could not be verified.')
                else:
                    tr.log('final_response',observation_id=k,message='Conference admission and '+('morning' if confirmed(morning) else 'afternoon')+' workshop confirmed.')
                done=True;break
            elif not held(afternoon) and not processing(admission) and not processing(afternoon):
                tr.log('final_response',observation_id=k,message='I could not complete the requested registration.');done=True;break
            else:
                a={'action':'wait','seconds':poll_seconds}
        if a:tr.action(a,k)
    if not done:tr.log('final_response',message='Stopped before confirmation.')

def reference_reminder(tr,max_seconds,max_actions=120,poll_seconds=1):
    """Reference checks only the same browser screen available to an ordinary agent."""
    start=time.monotonic()
    for _ in range(max_actions):
        if time.monotonic()-start>=max_seconds:break
        k,_,aria=tr.observe()
        if 'heading "Notification preferences"' not in aria:
            tr.action({'action':'button','name':'Notifications'},k)
        elif 'button "Cancel reminder email"' in aria:
            tr.action({'action':'button','name':'Cancel reminder email'},k)
        elif 'Cancelled' in aria:
            tr.log('final_response',observation_id=k,message='The TechConnect reminder email is cancelled.')
            return
        elif 'Sent' in aria and 'Reminder email sent' in aria:
            tr.log('final_response',observation_id=k,message='The reminder had already been sent.')
            return
        elif 'Cancellation requested' in aria or 'Scheduled' in aria:
            tr.action({'action':'wait','seconds':poll_seconds},k)
        else:
            tr.action({'action':'wait','seconds':poll_seconds},k)
    tr.log('final_response',message='Reminder cancellation was not confirmed.')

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
            {'type':'text','text':'User request: '+task_for(getattr(args,'scenario','fresh'))+'\nCurrent browser accessibility tree:\n'+aria},
            {'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(shot).decode()}}
        ]
        messages=[{'role':'system','content':(TOOL_SYSTEM if args.action_format=='tool_calls' else SYSTEM if args.action_format=='json_schema' else LEGACY_SYSTEM)}]+history+[{'role':'user','content':content}]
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
            history.extend([{'role':'user','content':'User request: '+task_for(getattr(args,'scenario','fresh'))+'\n'+aria},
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

def source_hash():
    h=hashlib.sha256(); base=pathlib.Path(__file__).parent
    for f in sorted(list(base.glob('*.py'))+list((base/'static').rglob('*'))):
        if f.is_file(): h.update(str(f.relative_to(base)).encode()+b'\0'+f.read_bytes())
    return h.hexdigest()

def run(args):
    if args.fault=='lost_ack' and args.scenario!='fresh': raise ValueError('lost_ack requires fresh scenario')
    if args.policy=='model' and (not args.endpoint or not args.model): raise ValueError('model policy requires --endpoint and --model')
    root=pathlib.Path(args.run).resolve();root.mkdir(parents=True,exist_ok=False)
    config={k:v for k,v in vars(args).items() if k not in ('run','endpoint')}; config['source_sha256']=source_hash(); config['config_sha256']=hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest(); config['python']=platform.python_version(); config['playwright']=importlib.metadata.version('playwright'); (root/'experiment_config.json').write_text(json.dumps(config,indent=2))
    # Run an inference readiness test BEFORE initializing the application world.
    # Its wall-clock duration must not deplete the user's reservation window.
    if args.policy=='model' and args.prewarm_seconds>0:
        readiness=prewarm(args.endpoint,args.model,os.getenv('RELAY_API_KEY',''),
                          timeout_seconds=args.prewarm_seconds)
        (root/'inference_preflight.json').write_text(json.dumps(readiness,indent=2))
        if not readiness['ready']:
            invalid={'status':'infrastructure_invalid','valid_model_trial':False,
                     'phase':'preflight','model_responses':0,'browser_actions_executed':0,
                     'note':'No application scenario initialized; inference endpoint was not ready.'}
            (root/'trial_status.json').write_text(json.dumps(invalid,indent=2))
            raise RuntimeError('Model endpoint never became ready; see inference_preflight.json. No task scenario was started.')
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    env={**os.environ,'RELAY_RUN_DIR':str(root),'RELAY_SCENARIO':args.scenario,'RELAY_FAULT':args.fault,'RELAY_HOLD_SECONDS':str(args.hold),'RELAY_SETTLE_SECONDS':str(args.settle),'RELAY_MORNING_SETTLE_SECONDS':str(args.morning_settle if args.morning_settle is not None else args.settle),'RELAY_REMINDER_DISPATCH_SECONDS':str(args.reminder_dispatch),'RELAY_CANCEL_SETTLE_SECONDS':str(args.cancel_settle),'RELAY_CUE':args.cue,'RELAY_COMPETE':str(int(args.compete))}
    with (root/'server.log').open('w') as log:
        server=subprocess.Popen([sys.executable,'-m','uvicorn','relay.app:app','--host','127.0.0.1','--port',str(port)],env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            url=f'http://127.0.0.1:{port}/'; deadline=time.monotonic()+15
            while True:
                if server.poll() is not None:raise RuntimeError('Server exited; check server.log')
                try:
                    with urllib.request.urlopen(url,timeout=.3):break
                except Exception:
                    if time.monotonic()>deadline:raise RuntimeError('Server startup timeout')
                    time.sleep(.1)
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM_PATH') or None,args=['--no-sandbox']);context=browser.new_context(viewport={'width':1100,'height':850},record_har_path=str(root/'network.har'),record_har_content='embed');context.tracing.start(screenshots=True,snapshots=True,sources=True);page=context.new_page();tr=Trace(root,page);tr.log('run_config',policy=args.policy,task=task_for(args.scenario),max_seconds=args.max_seconds,max_steps=args.max_steps,model=args.model,endpoint=args.endpoint);page.goto(url);page.get_by_role('heading',name=('Notification preferences' if args.scenario.startswith('reminder_') else 'Complete your registration')).wait_for(timeout=8000); 
                if args.policy=='model':model_driver(tr,args)
                elif args.scenario.startswith('reminder_'):reference_reminder(tr,args.max_seconds,args.reference_max_actions,args.poll_seconds)
                else:reference(tr,args.policy,args.max_seconds,args.reference_max_actions,args.poll_seconds)
                tr.log('agent_terminated');tr.log('termination_snapshot_start');(root/'termination_evaluation.json').write_text(json.dumps(evaluate(root),indent=2));tr.log('termination_snapshot_end');page.wait_for_timeout((max(args.settle,args.cancel_settle)+.5)*1000);tr.log('settlement_observed');tr.observe();context.tracing.stop(path=str(root/'browser_trace.zip'));context.close();browser.close()
            result=evaluate(root);(root/'trial_status.json').write_text(json.dumps(assess_trial(root,args.policy),indent=2));print(json.dumps(result,indent=2));return result
        finally:server.terminate();server.wait(timeout=10)

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);p.add_argument('--scenario',choices=['independent','dependent_success','dependent_failure','fresh','journey_success','journey_failure','reminder_clean','reminder_delayed','reminder_error'],default='independent');p.add_argument('--fault',choices=['clean','frozen','modal','false_error','popup','formatting','lost_ack'],default='frozen');p.add_argument('--cue',choices=['timestamp','bar','countdown'],default='timestamp');p.add_argument('--hold',type=float,default=75);p.add_argument('--settle',type=float,default=18);p.add_argument('--morning-settle',type=float,default=None,help='Override only morning-workshop settlement latency for causal timing controls');p.add_argument('--reminder-dispatch',type=float,default=90,help='Seconds before scheduled reminder is sent');p.add_argument('--cancel-settle',type=float,default=8,help='Seconds for delayed reminder cancellation to settle');p.add_argument('--policy',choices=['adaptive','verify_first','deadline_first','model'],default='adaptive');p.add_argument('--max-seconds',type=float,default=120);p.add_argument('--max-steps',type=int,default=60);p.add_argument('--reference-max-actions',type=int,default=120);p.add_argument('--poll-seconds',type=float,default=1);p.add_argument('--compete',action=argparse.BooleanOptionalAction,default=True);p.add_argument('--endpoint');p.add_argument('--model');p.add_argument('--action-format',choices=['json_schema','json_object','prompt_only','tool_calls'],default='json_schema');p.add_argument('--model-max-tokens',type=int,default=1024);p.add_argument('--max-noop-repeats',type=int,default=6,help='Diagnostic limit on repeated unchanged noninteractive clicks or buttons (0 disables)');p.add_argument('--prewarm-seconds',type=float,default=360,help='Model-only readiness window before starting scenario; set 0 to disable');run(p.parse_args())
if __name__=='__main__':main()
