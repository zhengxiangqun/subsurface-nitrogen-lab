"""Synthetic-only continuous tank integration and editable graph regression."""
import copy,math
import numpy as np
import pytest
from scipy.linalg import expm
from test_septic import example,run
from backend.engine import Session,CompiledModel,ModelError
from backend.septic import prepare_rows,register
from backend.septic_continuous import configure
from backend.isolation import specification,evaluate

@pytest.mark.parametrize('steps',[1,4,24,48,96])
def test_actual_substep_and_whole_day_ledgers(steps):
 d,r,_=example(5);s=run(configure(d,steps),r);v=s.history[-1];sub=s.snapshot()['subdaily']
 assert not s.model.unconnected_parameters and sub['completed_substeps']==steps
 assert sub['complete'] and len(sub['history'])==steps
 for h in s.history:
  for k in ['engine_n_residual','engine_water_residual','system_cod_residual','pretreatment_cod_residual']:assert abs(h[k])<1e-8
  assert h['aerobic_cod_1']+h['tank_nitr_1']*4.57<=2+1e-12
 for h in sub['history']:
  for k in ['n_residual','cod_residual','water_residual_l']:assert abs(h[k])<1e-9
 for key,target in [('field_water_l','field_water_l_d'),('field_n_g','field_n_g_d'),('field_cod_g','soil_cod_in')]:assert math.fsum(h[key] for h in sub['profile'])==pytest.approx(v[target])
 assert v['third_effluent_tn']<=v['third_end_tn'] and v['third_end_tn']==v['tank_tn_3']
 assert v['third_effluent_tn']==pytest.approx(v['field_tn'])

def test_passive_cstr_converges_to_independent_matrix_exponential():
 d,r,_=example(5)
 for key,meta in d['parameters'].items():
  if key.startswith('p_septic_') and key not in ('p_septic_volume','p_septic_oxygen_n','p_septic_cod_n'):meta['value']=0.
 d['parameters']['p_settle_frac']['value']=0.
 # Independent analytical continuous three-CSTR ammonium solution (g N).
 A=np.array([[-.25,0,0],[.25,-.5,0],[0,.5,-.5]])
 b=np.array([5.,0.,1.]);exact=np.linalg.solve(A,(expm(A*5)-np.eye(3))@b)
 errors=[]
 for n in [4,8,16,32,64]:
  s=run(configure(d,n),r);actual=np.array([s.state[f'st_tank{i}_nh'] for i in range(1,4)])
  errors.append(float(np.linalg.norm(actual-exact)))
 assert all(a>b for a,b in zip(errors,errors[1:])),errors
 assert errors[-1]<errors[0]/10 and errors[-2]/errors[-1]>1.8

def test_pause_midstep_state_commit_replay_and_edit():
 d,r,_=example(3);d=configure(d,8);s=Session(d,r,start_worker=False);before=s.state.copy()
 for _ in range(len(s.model.subdaily['members'])+2):assert s._step()
 s.control('pause');assert not s.running and s.completed==0 and s.state==before
 assert s.subdaily_run.index==1 and s.trace[s.last_node]['substep']==2
 while s.completed<3:assert s._step(),s.error
 expected=copy.deepcopy(s.history);s.control('seek',1)
 while s.completed<3:assert s._step(),s.error
 assert s.history==expected
 restored=Session(d,r,start_worker=False);restored.restore_trajectory(s.export_case());assert restored.history==expected
 edit=copy.deepcopy(d);next(n for n in edit['nodes'] if n['id']=='hydrolysis3')['outputs']['hydrolyzed_3']['expr']='org_available_3*(1-exp(-2*p_septic_hydrolysis3*septic_temperature_factor_3*septic_dt))'
 assert run(edit,r).history[-1]['out_nh_3']!=expected[-1]['out_nh_3']
 assert configure(edit,16)['nodes']==edit['nodes']

def test_model_isolation_repeats_real_graph_and_never_mutates_session():
 d,r,_=example(2);d=configure(d,8);s=Session(d,r,start_worker=False);s._prepare_day();spec=specification(s,'model','adm1');before=copy.deepcopy(s.export_case())
 o=evaluate(s,dict(kind='model',id='adm1',revision=s.revision,values={p['key']:p['value'] for p in spec['inputs']}))
 s.control('step_day');assert o['outputs']['out_nh_3']==pytest.approx(s.history[-1]['out_nh_3'])
 assert o['subdaily']['completed_substeps']==8 and abs(o['balances']['local_n_residual_g'])<1e-9
 other=Session(d,r,start_worker=False);other._prepare_day();assert other.export_case()==before
 spec=specification(s,'node','hydrolysis1');o=evaluate(s,dict(kind='node',id='hydrolysis1',revision=s.revision,values={p['key']:p['value'] for p in spec['inputs']}));assert o['subdaily'] is None

def test_function_change_that_breaks_physical_balance_cannot_commit():
 d,r,_=example(1);d=configure(d,8);next(n for n in d['nodes'] if n['id']=='exchange3')['outputs']['out_nh_3']['expr']='nh_reacted_3*exchange_3+1'
 s=Session(d,r,start_worker=False)
 while s._step():pass
 assert s.completed==0 and s.error and s.state['st_cum_input']==0

@pytest.mark.parametrize('steps',[0,1.5,289,float('nan')])
def test_invalid_step_counts_rejected(steps):
 with pytest.raises(ModelError):configure(example(1)[0],steps)

def test_custom_daily_function_requires_explicit_time_unit_review():
 d=example(1)[0];next(n for n in d['nodes'] if n['id']=='hydrolysis1')['outputs']['hydrolyzed_1']['expr']='0'
 with pytest.raises(ModelError,match='time-step review'):configure(d,8)

def test_zero_flow_and_dilution_allocation_profiles():
 from backend.management import configure as allocation
 d,r,_=example(2);d=configure(d,8);d=allocation(d,dict(mode=1,max_load=2.,active_only=0))
 for row in r:row['extra_water_l_d']=100.
 s=run(d,r);p=s.snapshot()['subdaily']['profile'];assert sum(h['field_water_l'] for h in p)==pytest.approx(s.history[-1]['field_water_l_d'])
 assert s.history[-1]['field_tn']<s.history[-1]['third_effluent_tn']
 for row in r:row.update(bw_q_l_d=0.,gw_q_l_d=0.,extra_water_l_d=0.)
 s=run(d,prepare_rows(r));assert all(h['field_tn'] is None for h in s.snapshot()['subdaily']['profile'])

def test_independent_2d_feedback_runs_same_subdaily_upstream():
 from backend.feedback import FeedbackPlume
 from backend.spatial import Config
 d,r,_=example(4);p=FeedbackPlume(Config(nx=8,nz=8,feedback_mode=1),configure(d,8))
 for row in r:
  v=p.advance(row,40);assert abs(v['system_residual'])<1e-6 and abs(v['system_water_residual'])<2e-7
 assert p.crop_state['st_septic_elapsed']==pytest.approx(4.) and p.upstream_gas>0

def test_api_upgrade_preserves_baseline_and_isolation():
 from fastapi import FastAPI
 from fastapi.testclient import TestClient
 d,r,_=example(3);s=run(d,r);baseline=copy.deepcopy(s.history);app=FastAPI();register(app,lambda:s,lambda **kw:None,lambda:s.snapshot())
 with TestClient(app) as c:
  old=s.export_case();v=c.post('/api/septic/subdaily',json=dict(revision=s.revision,steps=8,isolate=True));assert v.status_code==200 and v.json()['snapshot']['subdaily']['total_substeps']==8
  assert s.export_case()==old
  v=c.post('/api/septic/subdaily',json=dict(revision=s.revision,steps=8));assert v.status_code==200 and s.completed==3 and s.baseline==baseline and not s.running


def test_graph_allows_custom_substep_and_refuses_macro_feedback():
 d,r,_=example(1);d=configure(d,4)
 d['nodes'].append(dict(id='custom_substep',model='adm1',time_domain='septic_substep',title='Synthetic monitor',function='x',description='Synthetic',principle='Synthetic',outputs=dict(custom_transfer=dict(expr='out_nh_3*1',label='Custom step transfer',unit='g N',kind='nitrogen',aggregation='sum'))))
 d['model_outputs']['adm1'].append('custom_transfer');s=run(d,r);assert s.history[-1]['custom_transfer']==pytest.approx(s.history[-1]['out_nh_3'])
 next(n for n in d['nodes'] if n['id']=='custom_substep')['outputs']['custom_transfer']['expr']='soil_water_mm'
 # soil_water_mm is downstream of the condensed reactor, even if the node DAG itself is acyclic.
 with pytest.raises(ModelError,match='cycle'):CompiledModel(d)

def test_cumulative_cod_cannot_be_fabricated():
 d,r,_=example(1);d=configure(d,4);next(n for n in d['nodes'] if n['id']=='ledger')['outputs']['cum_cod_input']['expr']+=' + 1'
 s=Session(d,r,start_worker=False)
 while s._step():pass
 assert s.error and s.completed==0 and 'COD' in s.error['message']

def test_result_export_contains_real_substeps_and_flowweighted_profile():
 from backend.results_export import capture,build_files
 d,r,_=example(2);s=run(configure(d,4),r)
 frozen=capture(s,dict(export=lambda *args:dict(config={},day=0,reason='Not calculated',data=None)),'en');files,meta=build_files(frozen,1,2)
 import json
 sub=json.loads(files['latest_subdaily.json']);assert len(sub['history'])==4 and 'st_tank1_nh' in sub['history'][-1]
 assert b'field_n_g' in files['latest_leach_field_profile.csv'] and b'aggregation' in files['variable_dictionary.csv']
