"""Plant calendars: physical inventories, dates, regrowth, replay and real coupling."""
import copy,math
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fastapi.responses import JSONResponse
from backend.default_model import default_definition,demo_forcing
from backend.engine import Session,CompiledModel,ModelError
from backend.plant_management import build_definition,example_plan,export_plan,catalog,raw_planting_n
from backend.plant_api import register
from backend.isolation import specification,evaluate
from backend.spatial import Plume,Config


def run(template='rotation',days=365,plan=None,definition=None,forcing=None):
    definition=definition or build_definition(default_definition(),plan or example_plan(template),'en')
    s=Session(definition,forcing or demo_forcing(days),start_worker=False)
    while s.completed<days:
        assert s._step(),s.error
    return s

def constant(days=365,**changes):
    return [dict(r,temperature_c=20.,**changes) for r in demo_forcing(days)]

@pytest.mark.parametrize('template',['rotation','regrowth','perennial'])
def test_annual_independent_total_and_plant_ledgers(template):
    s=run(template);previous=sum(v['value'] for k,v in s.model.definition['states'].items() if k in s.model.definition['mass_states']);plant=0
    for r in s.history:
        stock=sum(r[s.model.definition['commits'][k]] for k in s.model.definition['mass_states'])
        external=r['q_l_d']*r['tn_mg_l']/1000+r['planting_n']
        assert abs(math.fsum([previous,external,-stock,-r['gas_day'],-r['leach_day'],-r['harvest_export_n']]))<1e-8
        assert abs(math.fsum([plant,r['planting_n'],r['crop_uptake'],-r['plant_n_new'],-r['plant_litter_n'],-r['plant_replaced_n'],-r['harvest_export_n'],-r['harvest_residue_n']]))<1e-9
        assert abs(r['n_residual'])<1e-8
        previous=stock;plant=r['plant_n_new']
    assert s.model.graph()['connection_check']['ready']
    assert s.state['st_cum_crop']==pytest.approx(s.state['st_plant_n']+s.state['st_cum_harvest']+s.state['st_cum_residue'],abs=1e-8)
    assert s.state['st_cum_harvest']>0

def test_rotation_has_real_uptake_after_the_legacy_day180_cutoff():
    s=run();assert any(r['crop_uptake']>0 for r in s.history[190:260])
    assert [r['day'] for r in s.history if r['plant_new']]==[60,141,271]
    for d in (140,270,365):
        assert s.history[d-1]['plant_n_new']==0
        assert s.history[d-1]['harvest_export_n']>0

def test_planting_date_and_growing_duration_change_actual_function_results():
    plan=example_plan('rotation');plan['rows']=plan['rows'][:1];plan['rows'][0].update(start_day=30,end_day=90)
    early=run(days=120,plan=plan)
    changed=copy.deepcopy(plan);changed['rows'][0].update(start_day=60,end_day=105)
    later=run(days=120,plan=changed)
    assert early.history[29]['plant_new']==1 and later.history[29]['plant_new']==0
    assert all(r['crop_uptake']==0 for r in later.history[:59])
    assert early.history[89]['plant_terminal']==1 and later.history[104]['plant_terminal']==1
    assert early.state['st_cum_crop']!=later.state['st_cum_crop']

def test_repeated_cut_resets_development_retains_roots_and_regrows():
    s=run('regrowth');r=s.history[99]
    assert r['plant_n_new']==pytest.approx(r['plant_n_preharvest']*(1-.55*.8))
    assert r['harvest_export_n']==pytest.approx(r['plant_n_preharvest']*.55*.8*.9)
    assert r['harvest_residue_n']==pytest.approx(r['plant_n_preharvest']*.55*.8*.1)
    assert r['gdd_committed']==0 and r['root_new']>0
    assert r['canopy_new']==pytest.approx(r['canopy_growing']*.2)
    assert s.history[100]['gdd_new']==s.history[100]['degree_days']
    assert any(v['crop_uptake']>0 for v in s.history[100:130])

def test_perennial_survives_dormancy_and_second_year_without_second_seed_input():
    plan=example_plan('perennial');plan['rows'][0].update(seed_biomass=2,seed_n=.05)
    s=run(days=730,plan=plan,forcing=constant(730))
    assert s.history[364]['plant_n_new']>0 and s.history[364]['plant_dormant']==1
    assert s.history[364]['crop_uptake']==0 and s.history[364]['plant_litter_n']>0
    assert s.history[424]['plant_new']==0 and s.history[424]['plant_season_start']==1
    assert s.history[424]['planting_n']==0 and s.state['st_cum_plant_input']==pytest.approx(2.)
    assert any(r['crop_uptake']>0 for r in s.history[425:500])

def test_new_crop_replaces_standing_perennial_without_losing_its_nitrogen():
    plan=example_plan('perennial');plan['rows'][0].update(start_day=1,end_day=100,cuts=[])
    annual=copy.deepcopy(example_plan()['rows'][0]);annual.update(id='next',start_day=120,end_day=200)
    plan['rows'].append(annual);s=run(plan=plan,forcing=constant())
    r=s.history[119];assert r['plant_replaced_n']==pytest.approx(s.history[118]['plant_n_new'])
    assert r['plant_replaced_n']>0 and r['org_pool']==pytest.approx(r['st_soil_org']+r['soil_org_in']+r['plant_replaced_n']+r['plant_litter_n'])

def test_zero_n_input_cannot_generate_plant_n_or_harvest_n():
    s=run('regrowth',forcing=constant(tn_mg_l=0.))
    assert s.state['st_cum_crop']==s.state['st_plant_n']==s.state['st_cum_harvest']==0

def test_cold_perennials_are_dormant_with_no_unearned_n_uptake():
    rows=[dict(r,temperature_c=-5.) for r in demo_forcing()]
    s=run('perennial',forcing=rows);assert all(r['crop_uptake']==0 for r in s.history)

def test_profile_choice_changes_real_growth_and_n_uptake():
    plan=example_plan();plan['rows']=plan['rows'][:1];plan['rows'][0].update(start_day=1,end_day=90)
    leaf=run(days=90,plan=plan,forcing=constant(90));fruit=copy.deepcopy(plan)
    profile=next(p for p in catalog() if p['id']=='tomato');fruit['rows'][0].update(plant='tomato',traits=profile['traits'])
    tomato=run(days=90,plan=fruit,forcing=constant(90))
    assert leaf.state['st_cum_crop']!=tomato.state['st_cum_crop']
    assert leaf.history[50]['root_growing']!=tomato.history[50]['root_growing']

def test_calendar_edits_preserve_custom_functions_and_parameter_pin_values():
    d=build_definition(default_definition(),example_plan(),'en');node=next(n for n in d['nodes'] if n['id']=='crop_uptake')
    node['outputs']['crop_uptake']['expr']='0.5*min(n_demand,n_supply,nh_available+no_available)'
    plan=export_plan(d);plan['rows'][0]['start_day']=45
    d=build_definition(d,plan,'en');assert next(n for n in d['nodes'] if n['id']=='crop_uptake')['outputs']['crop_uptake']['expr'].startswith('0.5*')
    assert CompiledModel(d).graph()['connection_check']['ready']
    s=run(definition=d);assert s.history[44]['plant_new']==1

@pytest.mark.parametrize('output,expression',[('planting_n','2*plant_new*crop_seed_n*p_area'),('plant_n_new','plant_n_preharvest*(1-harvest_remove_fraction)+1'),('cum_harvest','st_cum_harvest+harvest_export_n+1')])
def test_fake_input_inventory_and_export_fail_independent_checks(output,expression):
    plan=example_plan();plan['rows']=plan['rows'][:1];plan['rows'][0].update(start_day=1,end_day=90,seed_biomass=2,seed_n=.05)
    d=build_definition(default_definition(),plan,'en')
    next(n for n in d['nodes'] if output in n['outputs'])['outputs'][output]['expr']=expression
    s=Session(d,start_worker=False);before=copy.deepcopy(s.state)
    for _ in range(len(s.model.nodes)):
        if not s._step():break
    assert s.error and s.completed==0 and s.state==before

def test_saved_managed_and_legacy_trajectories_recompute_and_rewind():
    for template in ('rotation','regrowth'):
        s=run(template,days=180);case=s.export_case();other=Session(start_worker=False);other.restore_trajectory(case)
        assert other.history==s.history and other.state==s.state
        other.control('seek',99)
        while other.completed<180:assert other._step(),other.error
        assert other.state==s.state
    legacy=Session(start_worker=False)
    for _ in range(5):legacy.control('step_day')
    copy_session=Session(start_worker=False);copy_session.restore_trajectory(legacy.export_case());assert copy_session.history==legacy.history

def test_managed_model_and_each_function_remain_isolatable():
    s=run('regrowth',days=100)
    for kind,ident in [('model','dssat')]+[('node',n) for n in s.model.order if s.model.nodes[n]['model']=='dssat']:
        spec=specification(s,kind,ident);before=copy.deepcopy(s.state)
        result=evaluate(s,dict(kind=kind,id=ident,revision=s.revision,values={v['key']:v['value'] for v in spec['inputs']}))
        for key,value in result['outputs'].items():assert value==pytest.approx(s.history[-1][key]),key
        assert s.state==before and result['main_session_unchanged']
        if kind=='model':assert abs(result['balances']['plant_n_residual_g'])<1e-8

@pytest.mark.parametrize('flow_mode',['richards','prescribed'])
def test_spatial_plant_inventory_event_transfers_demand_cap_and_independent_balance(flow_mode):
    plan=example_plan('regrowth');r=plan['rows'][0];r.update(start_day=1,end_day=30,cuts=[dict(day=10,fraction=.8,export_fraction=.9),dict(day=20,fraction=.8,export_fraction=.9)],seed_biomass=2,seed_n=.05);r['traits']['root_initial']=.3
    s=run(days=30,plan=plan,forcing=constant(30));p=Plume(Config(nx=8,nz=8,max_dt=.2,flow_mode=flow_mode));previous=0.
    for row in s.history:
        result=p.advance(row,40);b=p.snapshot()['balance']
        assert abs(math.fsum([previous,result['input'],result['plant_input'],-result['stock'],-result['denitrification'],-result['leach'],-result['harvest_export']]))<1e-8
        assert abs(b['residual'])<1e-8 and result['uptake']<=row['n_demand']*.1+1e-12
        previous=result['stock']
    assert p.plant_n==0 and p.harvest_export>0 and p.plant_residue>0
    assert p.mass.min()>=-1e-10

def test_failed_spatial_management_day_rolls_back_both_soil_and_plant():
    s=run('regrowth',days=50);p=Plume(Config(nx=8,nz=8));p.advance(s.history[44],40);before=p.snapshot()
    bad=dict(s.history[45],harvest_export_fraction=2)
    with pytest.raises(ValueError):p.advance(bad,40)
    assert p.snapshot()==before


def test_calendar_api_apply_is_atomic_and_full_year_isolation_leaves_main_intact():
    s=Session(forcing=demo_forcing(30),start_worker=False);app=FastAPI();persisted=[]
    @app.exception_handler(ModelError)
    async def error(request,exc):return JSONResponse(dict(error=str(exc)),status_code=422)
    register(app,lambda:s,lambda **kw:persisted.append(kw),lambda:dict(snapshot=s.snapshot(),definition=s.model.definition),'en');client=TestClient(app)
    before=s.snapshot();plan=example_plan();plan['rows'][1]['start_day']=80
    assert client.post('/api/plants/apply',json=dict(plan=plan,revision=s.revision)).status_code==422
    assert s.snapshot()==before and not persisted
    plan=example_plan('regrowth');plan['rows'][0].update(start_day=1,end_day=30,cuts=[])
    result=client.post('/api/plants/isolate',json=dict(plan=plan,revision=s.revision));assert result.status_code==200
    assert result.json()['snapshot']['completed']==30 and s.snapshot()==before
    result=client.post('/api/plants/apply',json=dict(plan=plan,revision=s.revision));assert result.status_code==200
    assert s.completed==30 and not s.running and s.revision==2 and persisted
    assert client.get('/api/plants').json()['enabled']
    assert client.post('/api/plants/apply',json=dict(plan=plan,revision=1)).status_code==422

def test_calendar_apply_can_wait_at_day1_for_real_step_run_pause():
    s=Session(start_worker=False);p=example_plan();d=build_definition(s.model.definition,p,'en')
    s.replace_definition(d,'all');s.control('step_node')
    assert s.completed==0 and s.node_index==1
    s.control('pause');assert not s.running
    s.control('step_day');assert s.completed==1 and not s.running


def test_extra_function_outputs_and_custom_principles_survive_calendar_edits():
    d=build_definition(default_definition(),example_plan(),'en')
    n=next(n for n in d['nodes'] if n['id']=='phenology');n['principle']='user principle'
    n['outputs']['user_age_probe']=dict(expr='plant_age*2',label='probe',unit='d',kind='crop')
    updated=build_definition(d,export_plan(d),'en');n=next(n for n in updated['nodes'] if n['id']=='phenology')
    assert n['principle']=='user principle' and n['outputs']['user_age_probe']['expr']=='plant_age*2'
    CompiledModel(updated)

def test_inserting_or_removing_another_period_never_redirects_existing_function_pins():
    d=build_definition(default_definition(),example_plan(),'en');old=copy.deepcopy(d['plant_management']['rows'])
    plan=export_plan(d);extra=copy.deepcopy(plan['rows'][0]);extra.update(id='winter',name='winter',start_day=1,end_day=40,cuts=[])
    plan['rows'].insert(0,extra)
    updated=build_definition(d,plan,'en');mapping={r['id']:r['slot'] for r in updated['plant_management']['rows']}
    assert all(mapping[r['id']]==r['slot'] for r in old)
    assert mapping['winter'] not in [r['slot'] for r in old]
    assert next(n for n in updated['nodes'] if n['id']=='plant_period_spring')['outputs']['period_1']['expr'].endswith('else 0')
    plan=export_plan(updated);plan['rows']=[r for r in plan['rows'] if r['id']!='spring']
    removed=build_definition(updated,plan,'en');mapping={r['id']:r['slot'] for r in removed['plant_management']['rows']}
    assert mapping['summer']==2 and mapping['autumn']==3
    assert CompiledModel(removed).graph()['connection_check']['ready']

def test_calendar_floor_function_keeps_same_named_data_inputs_distinct():
    from backend.expressions import Expression
    assert Expression('floor((day-1)/365)').dependencies=={'day'}
    assert Expression('floor+1').dependencies=={'floor'}
    assert Expression('floor+floor(2.8)').evaluate({'floor':5})==7


def test_legacy_custom_sowing_threshold_is_never_replaced_with_current_clock():
    d=default_definition();d['parameters']['p_sowing_day']['value']=30
    n=next(n for n in d['nodes'] if n['id']=='phenology')
    n['outputs']['degree_days']['expr']='max(0,temperature_c-p_tbase) if day>=p_sowing_day+10 else 0'
    plan=example_plan();plan['rows']=plan['rows'][:1];plan['rows'][0].update(start_day=1,end_day=90)
    managed=build_definition(d,plan,'en')
    assert managed['parameters']['p_sowing_day']['value']==30
    s=run(days=45,definition=managed,forcing=constant(45))
    assert s.history[38]['degree_days']==0 and s.history[39]['degree_days']>0
    rebuilt=build_definition(managed,export_plan(managed),'en')
    assert rebuilt['parameters']['p_sowing_day']['value']==30
    assert 'p_sowing_day+10' in next(n for n in rebuilt['nodes'] if n['id']=='phenology')['outputs']['degree_days']['expr']
    assert CompiledModel(rebuilt).graph()['connection_check']['ready']
