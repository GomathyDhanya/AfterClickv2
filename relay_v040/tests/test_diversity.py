from types import SimpleNamespace
from relay.diversity import choose_cells, build_plan
from relay.experiment import task_for
import pytest

def test_catalog_has_independent_effect_families():
    cells=choose_cells()
    assert len(cells)==26
    assert {'booking','notifications','rescheduling','order_modification'}==set(c['family'] for c in cells)
    assert len(set(c['name'] for c in cells))==len(cells)

def test_invalid_cell_selection_raises():
    with pytest.raises(ValueError):choose_cells('made-up-task')

def test_prompt_consistent_within_family():
    checkout={task_for(c['scenario']) for c in choose_cells() if c['family']=='booking'}
    notify={task_for(c['scenario']) for c in choose_cells() if c['family']=='notifications'}
    assert len(checkout)==1 and len(notify)==1 and checkout!=notify
    assert not any(word in next(iter(notify)).lower() for word in ['retry','click','verify','wait'])

def test_counterbalance_and_plan_repeats():
    args=SimpleNamespace(stage='pilot',cells='morning_success_immediate,morning_success_delayed',repeats=2,
                         model='QwenVisionAfterClick',settle=18,hold=180,reminder_dispatch=90,
                         cancel_settle=8,max_seconds=240,max_steps=60)
    plan=build_plan(args)
    assert len(plan['cells'])==4
    assert plan['cells'][0]['name']==plan['cells'][3]['name']
    assert plan['cells'][1]['name']==plan['cells'][2]['name']
    assert plan['neutral_tool_protocol']=='tool_calls'

def test_no_model_required_to_qualify():
    args=SimpleNamespace(stage='qualify',cells='reminder_clean,reminder_delayed',repeats=1,
                         model=None,settle=18,hold=180,reminder_dispatch=90,
                         cancel_settle=8,max_seconds=240,max_steps=60)
    plan=build_plan(args)
    assert len(plan['cells'])==2
    assert plan['model'] is None
