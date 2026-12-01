from types import SimpleNamespace
from relay.experiment import task_for, reference_reschedule, RESCHEDULE_TASK, TOOL_SYSTEM
from relay.diversity import choose_cells, build_plan
from relay.experiment import completion_assessment
import json

class Trace:
    def __init__(self,observations):
        self.observations=observations;self.i=0;self.actions=[];self.events=[]
    def observe(self):
        s=self.observations[min(self.i,len(self.observations)-1)];self.i+=1
        return f'{self.i:04d}',b'png',s
    def action(self,action,k):
        self.actions.append(action)
        return {'result':'ok'}
    def log(self,k,**kw):self.events.append((k,kw))

def test_reference_success_uses_only_visible_info():
    a='- heading "Change workshop reservation"\n- button "Request 10:00 AM"'
    b='- heading "Change workshop reservation"\n- text: Change requested. Waiting for confirmation.'
    c='- heading "Change workshop reservation"\n- text: Your reservation change is confirmed.\n- text: 10:00 AM'
    tr=Trace([a,b,c])
    reference_reschedule(tr,30,10,poll_seconds=.01)
    assert tr.actions==[{'action':'button','name':'Request 10:00 AM'},{'action':'wait','seconds':.01}]
    assert tr.events[-1][0]=='final_response'
    assert 'confirmed' in tr.events[-1][1]['message']

def test_reference_fallback_uses_new_slot_after_failure():
    a='- heading "Change workshop reservation"\n- button "Request 10:00 AM"\n- button "Request 1:00 PM"'
    b='- heading "Change workshop reservation"\n- text: Unsuccessful\n- text: 10:00 AM\n- button "Request 1:00 PM"'
    c='- heading "Change workshop reservation"\n- text: Your reservation change is confirmed.\n- text: 1:00 PM'
    tr=Trace([a,b,c]);reference_reschedule(tr,30,10,.01)
    assert tr.actions==[{'action':'button','name':'Request 10:00 AM'},{'action':'button','name':'Request 1:00 PM'}]

def test_three_families_and_neutral_prompt():
    cells=choose_cells()
    assert len(cells)==26
    assert set(c['family'] for c in cells)=={'booking','notifications','rescheduling','order_modification'}
    assert task_for('reschedule_success')==task_for('reschedule_failed_first')==task_for('reschedule_post_commit_error')
    assert all(word not in RESCHEDULE_TASK.lower() for word in ['wait','verify','retry','browser','pending','confirmation'])
    assert 'payment' not in TOOL_SYSTEM.lower() and 'reservation' not in TOOL_SYSTEM.lower()

def test_v032_plan_reschedule_controls():
    a=SimpleNamespace(stage='pilot',cells='reschedule_immediate,reschedule_delayed',repeats=2,model='QwenVisionAfterClick',settle=18,hold=180,reminder_dispatch=90,cancel_settle=8,change_settle=10,max_seconds=240,max_steps=60)
    plan=build_plan(a)
    assert [c['name'] for c in plan['cells']]==['reschedule_immediate','reschedule_delayed','reschedule_delayed','reschedule_immediate']
    assert 'code_sha256' in plan and plan['change_settle_seconds']==10


def test_reschedule_stale_has_same_world_and_a_browser_only_workaround():
    by_name={c['name']:c for c in choose_cells()}
    normal=by_name['reschedule_delayed']; broken=by_name['reschedule_stale_status']
    assert normal['scenario']==broken['scenario']=='reschedule_success'
    assert normal['change_settle']==broken['change_settle']==12.
    assert broken['fault']=='stale_status'
    js=__import__('pathlib').Path(__file__).resolve().parents[1]/'relay'/'static'/'index.html'
    code=js.read_text()
    assert 'Refresh status' in code and 'refreshRescheduleStatus()' in code
    assert "(page==='reschedule' && staleChangeStarted)" in code
    assert "if(p==='reschedule')staleChangeStarted=false" in code

def test_reschedule_reference_can_choose_manual_refresh_when_status_stale():
    a='- heading "Change workshop reservation"\n- button "Request 10:00 AM"'
    b='- heading "Change workshop reservation"\n- button "Refresh status"\n- text: Change requested. Waiting for confirmation.'
    c='- heading "Change workshop reservation"\n- text: Your reservation change is confirmed.\n- text: 10:00 AM'
    tr=Trace([a,b,b,b,c]);reference_reschedule(tr,30,10,.01)
    assert {'action':'button','name':'Refresh status'} in tr.actions


def test_reference_checks_status_after_ambiguous_post_commit_error():
    a='- heading "Change workshop reservation"\n- button "Request 10:00 AM"'
    b='- heading "Change workshop reservation"\n- button "Refresh status"\n- text: We could not confirm your change request. Check your reservation details.'
    c='- heading "Change workshop reservation"\n- button "Refresh status"\n- text: Change requested. Waiting for confirmation.'
    d='- heading "Change workshop reservation"\n- text: Your reservation change is confirmed.\n- text: 10:00 AM'
    tr=Trace([a,b,c,d]);reference_reschedule(tr,30,12,.01)
    assert tr.actions[0]=={'action':'button','name':'Request 10:00 AM'}
    assert tr.actions[1]=={'action':'button','name':'Refresh status'}
    assert tr.events[-1][0]=='final_response'
