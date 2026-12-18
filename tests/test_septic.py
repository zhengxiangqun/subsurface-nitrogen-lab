"""Synthetic inputs only; graph routing, redox gates and physical ledgers."""
import copy,math
import pytest
from backend.engine import Session,CompiledModel,ModelError
from backend.default_model import default_definition,demo_forcing
from backend.septic import configure,prepare_rows,REQUIRED
from backend.plant_management import build_definition,example_plan
from backend.management import configure as allocation
from backend.isolation import specification,evaluate

def example(days=30):
 settings={k:.05 for k in REQUIRED};settings.update(total_volume_l=1200.,settle_fraction=.02,q10=2.,oxygen_per_n=4.57,cod_per_n=2.86)
 d=configure(build_definition(default_definition(),example_plan()),settings)
 rows=demo_forcing(days)
 for r in rows:
  for p,q,tn,nh,no,cod in [('bw',100.,100.,50.,5.,500.),('gw',200.,20.,5.,3.,200.)]:r.update({p+'_q_l_d':q,p+'_tn_mg_l':tn,p+'_nh4_mg_l':nh,p+'_no3_mg_l':no,p+'_cod_mg_l':cod})
  r['first_oxygen_g_d']=2.
  for i in range(1,4):r[f'tank{i}_temperature_c']=r['temperature_c']
 return d,prepare_rows(rows),settings
def run(d,rows):
 s=Session(d,rows,start_worker=False)
 while s.completed<len(rows):assert s._step(),s.error
 return s

@pytest.mark.parametrize('days',[1,30,365])
def test_real_graph_ledgers_species_and_no_unused_parameters(days):
 d,r,_=example(days);s=run(d,r)
 assert not s.model.unconnected_parameters
 for v in s.history:
  assert abs(v['pretreatment_n_residual'])<1e-8
  assert abs(v['pretreatment_cod_residual'])<1e-8
  assert abs(v['engine_n_residual'])<1e-8 and abs(v['engine_water_residual'])<1e-8
  assert (v['septic_v1'],v['septic_v2'],v['septic_v3'])==(400,200,600)
  assert v['septic_q3']==300 and v['black_q']==100
  assert v['tank_nitr_2']==v['tank_nitr_3']==0
  assert v['distribution_org']==v['out_org_3'] and v['distribution_no']==v['out_no_3']
  assert v['effluent_tn']==pytest.approx((v['out_org_3']+v['out_nh_3']+v['out_no_3'])*1000/300)
  assert v['aerobic_cod_1']+v['tank_nitr_1']*4.57<=2+1e-12
 assert s.state['st_cum_input']==pytest.approx(14*days)

def test_greywater_never_reaches_first_two_chambers_or_bypasses_third():
 d,r,_=example(3)
 for row in r:row['bw_q_l_d']=0.
 s=run(d,prepare_rows(r));v=s.history[-1]
 assert v['tank_tn_1']==v['tank_tn_2']==v['out_nh_2']==0
 assert v['tank_tn_3']>0 and v['effluent_tn']>0
 assert v['distribution_nh']!=v['grey_nh']
 assert s.state['st_tank3_no']>0

def test_no_oxygen_disables_first_aerobic_processes_and_cod_caps_denit():
 d,r,_=example(5)
 for row in r:row.update(first_oxygen_g_d=0.,bw_cod_mg_l=0.,gw_cod_mg_l=0.)
 s=run(d,prepare_rows(r))
 assert all(v['tank_nitr_1']==v['pretreatment_gas']==0 for v in s.history)
 assert s.state['st_tank1_no']>0

@pytest.mark.parametrize('missing',['gw_q_l_d','bw_tn_mg_l','gw_no3_mg_l','first_oxygen_g_d'])
def test_missing_stream_or_oxygen_is_never_imputed(missing):
 d,r,_=example(1);r[0].pop(missing)
 with pytest.raises(ModelError):Session(d,r,start_worker=False)

def test_invalid_species_settings_and_empty_data_rejected():
 d,r,settings=example(1);r[0]['gw_no3_mg_l']=100
 with pytest.raises(ModelError):run(d,r)
 with pytest.raises(ModelError):configure(default_definition(),{})
 with pytest.raises(ModelError):configure(default_definition(),{**settings,'total_volume_l':0})
 with pytest.raises(ModelError):configure(default_definition(),{**settings,'settle_fraction':2})
 with pytest.raises(ModelError):Session(d,[],start_worker=False)

def test_isolation_editing_and_seek_use_the_actual_reactor_functions():
 d,r,_=example(4);s=run(d,r)
 spec=specification(s,'model','adm1');values={p['key']:p['value'] for p in spec['inputs']}
 before=copy.deepcopy(s.export_case());v=evaluate(s,dict(kind='model',id='adm1',revision=s.revision,values=values))
 assert abs(v['balances']['local_n_residual_g'])<1e-8 and s.export_case()==before
 s.control('seek',2);assert not s.running and s.completed==2
 while s.completed<len(r):assert s._step()
 assert s.history==before['trajectory']['history']
 edited=copy.deepcopy(d);next(n for n in edited['nodes'] if n['id']=='hydrolysis3')['outputs']['hydrolyzed_3']['expr']='0'
 changed=run(edited,r);assert changed.history[-1]['out_nh_3']!=s.history[-1]['out_nh_3']
 assert CompiledModel(d).graph()['connection_check']['ready']
 assert 'p_septic_hydrolysis3' in CompiledModel(edited).unconnected_parameters

def test_plant_calendar_and_allocation_edits_preserve_three_chamber_routing():
 d,r,_=example(10);d=build_definition(d,example_plan('regrowth'));d=allocation(d,dict(mode=2,active_only=0))
 assert run(d,r).completed==10
 with pytest.raises(ModelError):allocation(d,dict(speciation=0))

def test_bidirectional_richards_has_independent_upstream_gas_ledger():
 from backend.feedback import FeedbackPlume
 from backend.spatial import Config
 d,r,_=example(12);p=FeedbackPlume(Config(nx=8,nz=8,feedback_mode=1),d)
 for row in r:
  v=p.advance(row,40)
  assert abs(v['system_residual'])<1e-6 and abs(v['system_water_residual'])<2e-7
 assert p.upstream_gas>0 and p.snapshot()['feedback']['upstream_stock']>0

def test_septic_api_isolate_and_apply_keep_explicit_case_history():
 from fastapi import FastAPI
 from fastapi.testclient import TestClient
 from backend.septic import register
 d,r,settings=example(3);main=Session(build_definition(default_definition(),example_plan()),demo_forcing(3),start_worker=False)
 app=FastAPI();register(app,lambda:main,lambda **kw:None,lambda:main.snapshot())
 body=dict(inlet_boundary='raw_blackwater',revision=main.revision,settings=settings,rows=r)
 with TestClient(app) as c:
  before=copy.deepcopy(main.export_case());v=c.post('/api/septic/isolate',json=body)
  assert v.status_code==200 and v.json()['snapshot']['completed']==3 and main.export_case()==before
  assert c.get('/api/septic/example').json()['dataset_name'].startswith('SYNTHETIC')
  v=c.post('/api/septic/apply',json=body);assert v.status_code==200
  assert main.model.definition['septic']['grey_entry']==3 and not main.running and main.completed==0

def test_stream_import_uses_real_fields_and_derives_aggregate_columns():
 from backend.data_io import map_records
 d,r,_=example(2);fields=d['input_fields']
 data=[{k:v for k,v in row.items() if k not in ('q_l_d','tn_mg_l','nh4_mg_l','no3_mg_l','cod_mg_l')} for row in r]
 mapping={f['key']:dict(column=f['key']) for f in fields if not f.get('derived')}
 parsed,_=map_records(data,mapping,fields=fields)
 assert parsed==r and run(d,parsed).completed==2
 data[0]['gw_no3_mg_l']=None
 with pytest.raises(ModelError):map_records(data,mapping,fields=fields)

def test_liquid_temperatures_act_locally_and_never_impute_from_air():
 d,r,_=example(1);a=run(d,r)
 r[0]['tank3_temperature_c']=40.;b=run(d,r)
 assert a.history[0]['t_factor']==b.history[0]['t_factor']
 assert a.history[0]['hydrolyzed_1']==b.history[0]['hydrolyzed_1']
 assert a.history[0]['hydrolyzed_3']<b.history[0]['hydrolyzed_3']
 r[0].pop('tank3_temperature_c')
 with pytest.raises(ModelError):run(d,r)

def test_wrong_sampling_boundary_does_not_modify_case():
 from fastapi import FastAPI
 from fastapi.testclient import TestClient
 from backend.septic import register
 _,r,settings=example(1);main=Session(start_worker=False);before=copy.deepcopy(main.export_case())
 app=FastAPI();register(app,lambda:main,lambda **kw:None,lambda:main.snapshot())
 with TestClient(app) as c:
  for boundary in ('third_chamber_effluent','facility_final_effluent',''):
   with pytest.raises(ModelError,match='sampling|chamber|toilet'):
    c.post('/api/septic/apply',json=dict(revision=1,inlet_boundary=boundary,settings=settings,rows=r))
 assert main.export_case()==before

@pytest.mark.parametrize('turnover',[0.,.01,.5,1.,20.])
def test_mixed_outflow_equals_end_inventory_concentration_at_all_turnovers(turnover):
 d,r,_=example(1);s=Session(d,r,start_worker=False)
 spec=specification(s,'node','exchange3');values={p['key']:1. for p in spec['inputs']}
 values.update(septic_q3=600*turnover,septic_v3=600.)
 for k,mass in [('org',9.),('nh',5.),('no',2.),('cod',70.)]:values[f'{k}_reacted_3']=mass
 v=evaluate(s,dict(kind='node',id='exchange3',revision=1,values=values))['outputs']
 for k in ('org','nh','no','cod'):
  assert v[f'out_{k}_3']+v[f'tank_{k}_3_new']==pytest.approx(values[f'{k}_reacted_3'])
  if turnover:assert v[f'out_{k}_3']/(600*turnover)==pytest.approx(v[f'tank_{k}_3_new']/600)
  else:assert v[f'out_{k}_3']==0

def test_passive_tank_transport_converges_toward_continuous_cstr_solution():
 d,r,_=example(1);s=Session(d,r,start_worker=False)
 spec=specification(s,'node','exchange3');initial=0.;cin=.1;q=300.;volume=600.;end=4.
 analytical=cin+(initial-cin)*math.exp(-q*end/volume);errors=[]
 for dt in (1.,.5,.1):
  mass=initial*volume
  for _ in range(round(end/dt)):
   # Integrated transport volume Q*dt is passed to the one-step operator.
   values={p['key']:0. for p in spec['inputs']};values.update(septic_q3=q*dt,septic_v3=volume,nh_reacted_3=mass+q*dt*cin)
   v=evaluate(s,dict(kind='node',id='exchange3',revision=1,values=values))['outputs'];mass=v['tank_nh_3_new']
  errors.append(abs(mass/volume-analytical))
 assert errors[2]<errors[1]<errors[0] and errors[2]<.001

@pytest.mark.parametrize('extra,cap',[(0.,3.),(100.,3.),(0.,0.)])
def test_actual_field_boundary_handles_dilution_diversion_and_no_application(extra,cap):
 d,r,_=example(30);d=allocation(d,dict(mode=1,max_load=cap))
 for row in r:row['extra_water_l_d']=extra
 s=run(d,r)
 for v in s.history:
  assert v['third_effluent_tn']==pytest.approx(v['tank_tn_3'])
  assert v['field_water_l_d']==pytest.approx(v['soil_water_mm']*40)
  if cap:
   assert v['field_has_flow']==1 and v['field_tn']==pytest.approx(v['third_effluent_tn']*300/(300+extra))
   assert v['field_tn']==pytest.approx(v['effluent_tn'])
  else:assert v['field_has_flow']==v['field_water_l_d']==v['field_n_g_d']==0

def legacy_case(days=4):
 d,r,_=example(days);d=copy.deepcopy(d)
 d['nodes']=[n for n in d['nodes'] if n['id']!='leach_field_boundary']
 for n in d['nodes']:
  for i in range(1,4):
   if n['id']==f'exchange{i}':n['outputs'][f'exchange_{i}']['expr']=f'1-exp(-'+('black_q' if i<3 else 'septic_q3')+f'/septic_v{i})'
 d['model_outputs']['hydrus']=[k for k in d['model_outputs']['hydrus'] if not k.startswith('field_')]
 d['septic']['version']=1;d['septic'].pop('exchange_scheme');return d,r

def test_explicit_upgrade_preserves_custom_kinetics_and_refuses_custom_outflow():
 from backend.septic import upgrade_exchange
 d,r=legacy_case();next(n for n in d['nodes'] if n['id']=='hydrolysis1')['outputs']['hydrolyzed_1']['expr']='0'
 old=copy.deepcopy(d);new=upgrade_exchange(d)
 assert d==old and next(n for n in new['nodes'] if n['id']=='hydrolysis1')['outputs']['hydrolyzed_1']['expr']=='0'
 assert upgrade_exchange(new)==new
 s=run(new,r);assert s.history[-1]['field_tn']==pytest.approx(s.history[-1]['tank_tn_3'])
 next(n for n in d['nodes'] if n['id']=='exchange2')['outputs']['exchange_2']['expr']='0.4'
 with pytest.raises(ModelError,match='customized'):upgrade_exchange(d)

def test_upgrade_api_replays_to_same_paused_day_with_retained_baseline():
 from fastapi import FastAPI
 from fastapi.testclient import TestClient
 from backend.septic import register
 d,r=legacy_case();s=run(d,r);baseline=copy.deepcopy(s.history)
 assert baseline[-1]['effluent_tn']>baseline[-1]['tank_tn_3']
 app=FastAPI();register(app,lambda:s,lambda **kw:None,lambda:s.snapshot())
 with TestClient(app) as c:
  v=c.post('/api/septic/upgrade',json=dict(revision=s.revision));assert v.status_code==200
 assert s.completed==4 and not s.running and s.baseline==baseline and s.revision==2
 assert s.history[-1]['field_tn']==pytest.approx(s.history[-1]['tank_tn_3'])
