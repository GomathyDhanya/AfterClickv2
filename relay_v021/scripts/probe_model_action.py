"""Replay a model's FIRST recorded request with constrained output, without browser effects."""
import argparse, json, os, pathlib, urllib.error, urllib.request
from relay.actions import action_response_format, parse_browser_action

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--from-run',required=True)
    p.add_argument('--endpoint',required=True)
    p.add_argument('--model',required=True)
    p.add_argument('--action-format',choices=['json_schema','json_object','prompt_only'],default='json_schema')
    a=p.parse_args()
    eventfile=pathlib.Path(a.from_run)/'browser_events.jsonl'
    event=next((json.loads(s) for s in eventfile.read_text().splitlines()
                if json.loads(s).get('kind')=='model_start'),None)
    if event is None:
        raise SystemExit('No model_start found in '+str(eventfile))
    request_payload=event['request']
    request_payload.update(model=a.model,max_tokens=1024,reasoning_effort='none')
    rfmt=action_response_format(a.action_format)
    if rfmt: request_payload['response_format']=rfmt
    else: request_payload.pop('response_format',None)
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
    print('VALIDATED ACTION:',parse_browser_action(content))

if __name__=='__main__':main()
