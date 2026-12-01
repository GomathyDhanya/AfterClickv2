import json,tempfile,threading,unittest
from http.server import BaseHTTPRequestHandler,HTTPServer
from pathlib import Path
from types import SimpleNamespace
from playwright.sync_api import sync_playwright
from afterclick.study import execute,design
from afterclick.world import World,Cell

class StudyTests(unittest.TestCase):
    def test_deadline_and_idempotency(self):
        now=[10.]
        w=World(Cell('independent','friction','success',4,8),lambda:now[0])
        w.act('pay')
        now[0]+=3
        w.act('pay')
        self.assertEqual(w.events[-1]['effect'],'idempotent replay')
        self.assertEqual(w.remaining(),1)
        now[0]+=1
        w.act('reserve')
        self.assertFalse(w.b)
        now[0]+=4
        self.assertEqual(w.state(),'success')

    def test_design(self):
        for rq,n in [('rq1',6),('rq2',3),('rq3',8),('rq4',48)]:
            matrix=design(rq,[12,20,40],8)
            self.assertEqual(len(set(matrix)),n)

    def test_model_public_tools_and_double_payment(self):
        names=iter(['Submit morning payment','Reserve afternoon workshop'])
        requests=[]
        class Endpoint(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                request=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append(request['messages'][-1]['content'][0]['text'])
                name=next(names,None)
                msg={'content':'Both sessions are booked.'}
                if name:
                    msg={'tool_calls':[{'id':'abc','type':'function','function':{
                        'name':'browser_click_button','arguments':json.dumps({'name':name})}}]}
                raw=json.dumps({'choices':[{'message':msg}]}).encode()
                self.send_response(200);self.end_headers();self.wfile.write(raw)
        with HTTPServer(('127.0.0.1',0),Endpoint) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                with tempfile.TemporaryDirectory() as d,sync_playwright() as pw,pw.chromium.launch() as b:
                    args=SimpleNamespace(model='fixture',endpoint=f'http://127.0.0.1:{server.server_port}',
                        pace=0,block=1,rq='rq3',steps=6,timeout=20)
                    result=execute(b,Cell('fallback','friction','success',None,3),'ordinary','model',args,Path(d)/'trial')
            finally:server.shutdown();thread.join()
        self.assertEqual(result['workshop_charges'],2)
        self.assertTrue(result['wrong_commitment'])
        self.assertTrue(result['finish_pending'])
        self.assertFalse(result['observed_receipt'])
        self.assertIn('Confirmation panel unavailable',requests[1])
        self.assertNotIn('Morning workshop paid.',requests[1])
        self.assertEqual(result['termination'],'voluntary')
