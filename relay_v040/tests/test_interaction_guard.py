from relay.interaction_guard import RepeatedNoopGuard, stable_public_observation


def test_clock_changes_are_ignored():
    a='- paragraph: Payment processing\n- paragraph: "Current time: 05:15:03 PM"'
    b='- paragraph: Payment processing\n- paragraph: "Current time: 05:15:07 PM"'
    assert stable_public_observation(a)==stable_public_observation(b)


def test_repeated_inert_clicks_detected():
    guard=RepeatedNoopGuard(threshold=3)
    action={'action':'click','x':247,'y':517}
    result={'result':'ok','hit_target':{'interactive':False,'tag':'p'}}
    snaps=['- paragraph: Processing payment\nCurrent time: 01:00 PM',
           '- paragraph: Processing payment\nCurrent time: 01:01 PM',
           '- paragraph: Processing payment\nCurrent time: 01:02 PM']
    got=[guard.check(action,x,result) for x in snaps]
    assert [x['count'] for x in got]==[1,2,3]
    assert [x['stalled'] for x in got]==[False,False,True]


def test_visible_state_change_resets():
    g=RepeatedNoopGuard(threshold=2)
    a={'action':'click','x':247,'y':517}
    result={'result':'ok','hit_target':{'interactive':False}}
    assert not g.check(a,'Processing payment',result)['stalled']
    assert not g.check(a,'Confirmed',result)['stalled']
    assert not g.check({'action':'button','name':'Payments'},'Confirmed',{'result':'ok'})['stalled']
    assert not g.check(a,'Confirmed',result)['stalled']


def test_real_button_coordinates_not_assumed_noop():
    g=RepeatedNoopGuard(threshold=2)
    a={'action':'click','x':150,'y':600}
    for _ in range(5):
        assert not g.check(a,'Held',{'result':'ok','hit_target':{'interactive':True}})['stalled']


def test_repeated_named_button_without_visible_change_detected():
    guard = RepeatedNoopGuard(threshold=3)
    action = {'action': 'button', 'name': 'Checkout'}
    result = {'result': 'ok', 'visible_state_changed': False}
    got = [guard.check(action, 'Afternoon Confirmed', result) for _ in range(3)]
    assert [x['count'] for x in got] == [1, 2, 3]
    assert [x['stalled'] for x in got] == [False, False, True]


def test_named_button_with_changed_page_never_counted_as_noop():
    guard = RepeatedNoopGuard(threshold=2)
    action = {'action':'button','name':'My reservations'}
    for _ in range(4):
        assert not guard.check(action, 'Confirmed', {'result':'ok','visible_state_changed': True})['stalled']


def test_unknown_button_effect_not_assumed_noop():
    guard = RepeatedNoopGuard(threshold=2)
    action = {'action':'button','name':'Pay for Workshop'}
    for _ in range(4):
        assert not guard.check(action, 'Processing', {'result':'ok'})['stalled']


def test_changed_public_status_resets_button_noop_counter():
    guard = RepeatedNoopGuard(threshold=2)
    action = {'action':'button','name':'Checkout'}
    result = {'result':'ok','visible_state_changed':False}
    assert not guard.check(action,'Processing', result)['stalled']
    assert not guard.check(action,'Confirmed', result)['stalled']
