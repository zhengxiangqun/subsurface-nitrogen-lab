import copy
import pytest
from backend.engine import Session,ModelError
from backend.default_model import default_definition,demo_forcing
from backend.isolation import specification,evaluate


@pytest.fixture
def calculated():
    session=Session(forcing=demo_forcing(10),start_worker=False)
    for _ in range(10):session.control('step_day')
    assert not session.error
    return session


@pytest.mark.parametrize('ident',[n['id'] for n in default_definition()['nodes']])
def test_every_function_runs_in_isolation_and_matches_full_calculation(calculated,ident):
    before=calculated.snapshot()
    spec=specification(calculated,'node',ident)
    assert all(f['value'] is not None for f in spec['inputs'])
    result=evaluate(calculated,dict(kind='node',id=ident,revision=spec['revision'],values={f['key']:f['value'] for f in spec['inputs']}))
    assert result['outputs']==pytest.approx(before['trace'][ident]['outputs'])
    assert calculated.snapshot()==before


@pytest.mark.parametrize('ident',['adm1','hydrus','dndc','dssat','ledger'])
def test_each_model_runs_separately_with_supplied_boundaries(calculated,ident):
    before=calculated.snapshot()
    spec=specification(calculated,'model',ident)
    result=evaluate(calculated,dict(kind='model',id=ident,revision=spec['revision'],values={f['key']:f['value'] for f in spec['inputs']}))
    for key,value in result['outputs'].items():
        assert value==pytest.approx(before['values'][key])
    assert all(abs(v)<1e-7 for v in result['balances'].values())
    assert calculated.snapshot()==before


def test_manual_input_changes_result_without_touching_system(calculated):
    spec=specification(calculated,'node','source')
    values={f['key']:f['value'] for f in spec['inputs']}
    values['q_l_d']=200
    values['tn_mg_l']=100
    before=copy.deepcopy(calculated.state)
    result=evaluate(calculated,dict(kind='node',id='source',revision=spec['revision'],values=values))
    assert result['outputs']['feed_n']==20
    assert calculated.state==before


def test_missing_boundary_and_old_revision_are_rejected(calculated):
    with pytest.raises(ModelError,match='required boundaries'):
        evaluate(calculated,dict(kind='node',id='source',revision=calculated.revision,values={}))
    with pytest.raises(ModelError,match='modified'):
        evaluate(calculated,dict(kind='node',id='source',revision=calculated.revision-1,values={}))
