import copy
import pytest
from backend.engine import Session,ModelError
from backend.default_model import demo_forcing

def test_hot_edit_history_replays_with_historical_definitions():
    original=Session(forcing=demo_forcing(5),start_worker=False)
    original.control('step_day')
    definition=copy.deepcopy(original.model.definition)
    definition['parameters']['p_area']['value']=80
    original.replace_definition(definition,'current')
    assert len(original.trace)==25 and original.trace['source']['day']==1
    from backend.isolation import specification
    boundary=specification(original,'node','effluent')
    assert next(v for v in boundary['inputs'] if v['key']=='p_area')['value']==80
    original.control('step_day')
    exported=copy.deepcopy(original.export_case())
    restored=Session(start_worker=False)
    restored.restore_trajectory(exported)
    assert restored.history==original.history
    assert restored.state==original.state
    assert restored.model.definition==original.model.definition
    assert restored.history[0]['p_area']==40 and restored.history[1]['p_area']==80
    restored.control('step_day');original.control('step_day')
    assert restored.history==original.history

def test_tampered_archive_cannot_replace_live_state():
    source=Session(forcing=demo_forcing(1),start_worker=False);source.control('step_day')
    case=copy.deepcopy(source.export_case());case['trajectory']['history'][0]['feed_n']*=2
    target=Session(start_worker=False);before=target.state.copy()
    with pytest.raises(ModelError,match='differs'):target.restore_trajectory(case)
    assert target.completed==0 and target.state==before
