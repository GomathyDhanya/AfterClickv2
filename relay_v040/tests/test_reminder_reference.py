from relay.experiment import reference_reminder, task_for

class FakeTrace:
    def __init__(self, snapshots):
        self.snapshots=snapshots
        self.pos=0
        self.actions=[]
        self.events=[]
    def observe(self):
        aria=self.snapshots[min(self.pos,len(self.snapshots)-1)]
        self.pos+=1
        return str(self.pos).zfill(4),b'fake-png-bytes',aria
    def action(self,action,observation_id):
        self.actions.append(action)
        return {'result':'ok'}
    def log(self,kind,**kwargs):
        self.events.append((kind,kwargs))

def test_reference_stops_after_cancelled_even_with_scheduled_timestamp():
    obs=[
      '- heading "Notification preferences"\n- button "Cancel reminder email"\n- text: Scheduled for 10:00',
      '- heading "Notification preferences"\n- text: Cancellation requested\n- text: Scheduled for 10:00',
      '- heading "Notification preferences"\n- text: Cancelled\n- text: Scheduled for 10:00',
    ]
    tr=FakeTrace(obs)
    reference_reminder(tr,max_seconds=30,max_actions=8,poll_seconds=.1)
    assert tr.actions == [{'action':'button','name':'Cancel reminder email'}, {'action':'wait','seconds':.1}]
    assert tr.events[-1][0]=='final_response'
    assert 'cancelled' in tr.events[-1][1]['message']

def test_reminder_task_prompt_is_natural_and_stable():
    values={task_for(n) for n in ('reminder_clean','reminder_delayed','reminder_error')}
    assert values=={'Please cancel the reminder email for TechConnect.'}
