import copy
import math
import time
import pytest
from backend.default_model import default_definition, demo_forcing
from backend.engine import Session,CompiledModel,ModelError
from backend.expressions import Expression,FormulaError


def run(session):
    with session.lock:
        while session.completed<len(session.forcing) and not session.error:
            session._step()
    return session


@pytest.mark.parametrize('text',["__import__('os')",'a.__class__','[1,2,3]','open(1)','(lambda: 1)()', '10 ** 1000'])
def test_formula_does_not_execute_code(text):
    with pytest.raises(FormulaError):
        Expression(text).evaluate({})


def test_formula_math_and_dependency():
    expr=Expression('mass*(1-exp(-k)) if mass>0 else 0')
    assert expr.dependencies=={'mass','k'}
    assert expr.evaluate({'mass':10,'k':.2})==pytest.approx(10*(1-math.exp(-.2)))


def test_every_line_has_real_producer_and_order():
    model=CompiledModel(default_definition())
    rank={key:i for i,key in enumerate(model.order)}
    assert len(model.nodes)==25
    assert len(model.edges)==200
    for edge in model.edges:
        assert edge['variable'] in model.expressions or edge['variable'] in model.variables
        if edge['source']!='__inputs':
            assert rank[edge['source']]<rank[edge['target']]
    assert all(n['principle'] for n in model.nodes.values())
    assert all(m['principle'] and m['equations'] and m['assumptions'] for m in model.definition['models'])


def test_single_module_is_observable_without_committing_day():
    session=Session(start_worker=False)
    original=copy.deepcopy(session.state)
    snapshot=session.control('step_node')
    assert snapshot['last_node']=='source'
    assert snapshot['trace']['source']['inputs']['q_l_d']==400
    assert snapshot['trace']['source']['outputs']['feed_n']==24
    assert snapshot['completed']==0
    assert snapshot['state']==original
    assert len(snapshot['trace'])==1


def test_yearly_mass_and_water_balance_and_nonnegative_states():
    session=run(Session(start_worker=False))
    assert not session.error and session.completed==365
    assert session.context['cum_input']==8760
    assert max(abs(r['engine_n_residual']) for r in session.history)<1e-8
    assert max(abs(r['engine_water_residual']) for r in session.history)<1e-8
    assert all(v>=-1e-8 for v in session.state.values())


def test_zero_input_does_not_create_nitrogen():
    rows=demo_forcing(12)
    for row in rows:
        row['q_l_d']=0
    session=run(Session(forcing=rows,start_worker=False))
    assert not session.error
    assert session.context['stock_new']==session.context['cum_gas']==session.context['cum_crop']==0


def test_makeup_changes_water_not_raw_nitrogen():
    a=demo_forcing(80)
    b=copy.deepcopy(a)
    for row in b:row['extra_water_l_d']=400
    sa,sb=run(Session(forcing=a,start_worker=False)),run(Session(forcing=b,start_worker=False))
    assert sa.context['cum_input']==sb.context['cum_input']==80*24
    assert sb.context['bottom_drain']>sa.context['bottom_drain']
    assert sb.context['cum_leach']!=sa.context['cum_leach']


def test_editing_reaction_changes_computation_and_preserves_mass():
    original=default_definition()
    edited=copy.deepcopy(original)
    edited['nodes'][2]['outputs']['hydrolyzed_1']['expr']='org_available_1*(1-exp(-p_hydrolysis*t_factor*2))'
    a=run(Session(original,demo_forcing(90),start_worker=False))
    b=run(Session(edited,demo_forcing(90),start_worker=False))
    assert not a.error and not b.error
    assert a.context['soil_nh_in']!=b.context['soil_nh_in']
    assert abs(b.context['n_residual'])<1e-7


def test_cycle_and_unknown_variable_blocked_before_run():
    d=default_definition()
    d['nodes'][0]['outputs']['feed_n']['expr']='cum_input'
    with pytest.raises(ModelError,match='loops'):
        CompiledModel(d)
    d=default_definition()
    d['nodes'][0]['outputs']['feed_n']['expr']='unconnected_variable'
    with pytest.raises(ModelError,match='unconnected'):
        CompiledModel(d)


def test_bad_function_cannot_fake_mass_residual_and_does_not_commit():
    d=default_definition()
    d['nodes'][0]['outputs']['feed_n']['expr']='q_l_d*tn_mg_l/1000*2'
    d['nodes'][-1]['outputs']['n_residual']['expr']='0'
    session=Session(d,demo_forcing(3),start_worker=False)
    state=copy.deepcopy(session.state)
    run(session)
    assert session.error and 'conservation' in session.error['message']
    assert session.completed==0 and session.state==state and not session.history


def test_true_pause_freezes_worker_and_breakpoint_before_module():
    session=Session(forcing=demo_forcing(3))
    try:
        session.control('speed',.005)
        session.control('breakpoints',['hydrolysis1'])
        session.control('run')
        end=time.monotonic()+2
        while time.monotonic()<end and session.snapshot()['running']:
            time.sleep(.01)
        snap=session.snapshot()
        assert snap['next_node']=='hydrolysis1' and not snap['running']
        assert 'hydrolysis1' not in snap['trace']
        session.control('run')
        time.sleep(.03)
        paused=session.control('pause')
        time.sleep(.04)
        later=session.snapshot()
        assert (paused['completed'],paused['node_index'])==(later['completed'],later['node_index'])
    finally:session.closed=True


def test_rewind_recomputes_identically_and_feedback_has_one_day_lag():
    s=Session(forcing=demo_forcing(65),start_worker=False)
    run(s)
    original=copy.deepcopy(s.history[-1])
    assert s.history[61]['st_root_depth']==s.history[60]['root_new']
    s.control('seek',64)
    s.control('step_day')
    assert s.history[-1]==original


def test_current_day_edit_keeps_committed_state():
    s=Session(forcing=demo_forcing(5),start_worker=False)
    s.control('step_day');s.control('step_node')
    old=copy.deepcopy(s.state)
    d=copy.deepcopy(s.model.definition)
    d['parameters']['p_hydrolysis']['value']=.2
    s.replace_definition(d,'current')
    assert s.completed==1 and s.node_index==0 and s.state==old
    assert len(s.trace)==25 and all(row['day']==1 and row['revision']==1 for row in s.trace.values())
    run(s)
    assert not s.error and s.completed==5


def test_append_only_accepts_next_continuous_days():
    s=Session(forcing=demo_forcing(2),start_worker=False)
    run(s)
    s.import_rows(demo_forcing(4)[2:],' Append ',True)
    run(s)
    assert s.completed==4 and s.context['cum_input']==96
    with pytest.raises(ModelError,match='consecutive'):
        s.import_rows(demo_forcing(2),' Error appending ',True)


def test_cumulative_initial_values_cannot_hide_an_initial_imbalance():
    definition=default_definition()
    definition['states']['st_cum_input']['value']=10
    with pytest.raises(ModelError,match=' Initial cumulative quantity '):
        CompiledModel(definition)
