"""Replay a model's FIRST recorded browser observation with the selected output protocol; no browser effects."""
import argparse, json, os, pathlib, urllib.error, urllib.request
from relay.actions import action_response_format, parse_browser_action
from relay.tool_protocol import BROWSER_TOOLS, parse_browser_tool_choice
from relay.experiment import SYSTEM, LEGACY_SYSTEM, TOOL_SYSTEM

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--from-run',required=True)
    p.add_argument('--endpoint',required=True)
    p.add_argument('--model',required=True)
    p.add_argument('--action-format',choices=['json_schema','json_object','prompt_only','tool_calls'],default='json_schema')
    a=p.parse_args()
    eventfile=pathlib.Path(a.from_run)/'browser_events.jsonl'
    event=next((json.loads(s) for s in eventfile.read_text().splitlines()
                if json.loads(s).get('kind')=='model_start'),None)
    if event is None:
        raise SystemExit('No model_start found in '+str(eventfile))
    request_payload=event['request']
    request_payload.update(model=a.model,max_tokens=1024,reasoning_effort='none')
    # The supplied run used the previous protocol. Use the CURRENT instructions
    # with the recorded observation; otherwise the probe is not representative.
    request_payload['messages'][0] = {'role':'system','content':TOOL_SYSTEM if a.action_format=='tool_calls' else SYSTEM if a.action_format=='json_schema' else LEGACY_SYSTEM}
    request_payload.pop('tools',None)
    request_payload.pop('tool_choice',None)
    request_payload.pop('parallel_tool_calls',None)
    request_payload.pop('response_format',None)
    if a.action_format=='tool_calls':
        request_payload.update(tools=BROWSER_TOOLS,tool_choice='auto')
    else:
        rfmt=action_response_format(a.action_format)
        if rfmt: request_payload['response_format']=rfmt
    headers={'Content-Type':'application/json'}
    if os.getenv('RELAY_API_KEY'):
        headers['Authorization']='Bearer '+os.environ['RELAY_API_KEY']
    req=urllib.request.Request(a.endpoint,data=json.dumps(request_payload).encode(),headers=headers)
    try:
        with urllib.request.urlopen(req,timeout=120) as response:
            body=json.load(response)
    except urllib.error.HTTPError as e:
        print('HTTP',e.code,'body:',e.read(2000).decode(errors='replace'))
        raise SystemExit(1)
    result=body['choices'][0]
    content=result['message'].get('content')
    print('RAW RESPONSE:',repr(content))
    print('FINISH REASON:',result.get('finish_reason'))
    print('TOKENS:',json.dumps(body.get('usage')))
    if a.action_format=='tool_calls':
        calls=result['message'].get('tool_calls') or []
        print('TOOL CALLS:',json.dumps(calls,indent=2))
        if not calls:
            raise SystemExit('PROBE DID NOT PRODUCE A FUNCTION CALL. The tool-call path is not yet qualified.')
        print('VALIDATED ACTION:',parse_browser_tool_choice(result)[0])
    else:
        print('VALIDATED ACTION:',parse_browser_action(content, mode=a.action_format))

if __name__=='__main__':main()
