"""Synthetic physical checks for actual nitrate inputs and graph-native allocation."""
import copy,math
import pytest
from backend.default_model import default_definition,demo_forcing
from backend.engine import Session,ModelError
from backend.management import configure
from backend.plant_management import build_definition,example_plan
from backend.spatial import Config,Plume
from backend.isolation import specification,evaluate
from backend.comparison import compare

def example(days=12,**settings):
 d=configure(build_definition(default_definition(),example_plan()),settings)
 rows=demo_forcing(days)
 for r in rows:r.update(nh4_mg_l=20.,no3_mg_l=10.)
 return d,rows
def run(d,rows):
 s=Session(d,rows,start_worker=False)
 while s.completed<len(rows):assert s._step(),s.error
 return s

@pytest.mark.parametrize('mode',[0,1,2])
def test_whole_system_boundary_includes_actual_diverted_effluent(mode):
 d,rows=example(mode=mode,max_load=3,speciation=1);s=run(d,rows)
 assert s.model.graph()['connection_check']['ready']
 stock=math.fsum(s.state[k] for k in d['mass_states'])
 residual=s.initial_n+s.state['st_cum_input']+s.state['st_cum_plant_input']-stock-s.state['st_cum_harvest']-s.state['st_cum_gas']-s.state['st_cum_leach']-s.state['st_cum_diverted']
 assert abs(residual)<1e-8
 assert s.state['st_cum_input']==pytest.approx(sum(r['q_l_d']*r['tn_mg_l']/1000 for r in rows))
 for r in s.history:
  assert r['distribution_no']==pytest.approx(r['q_l_d']*r['no3_mg_l']/1000)
  assert r['soil_no_in']==pytest.approx(r['distribution_no']*r['application_fraction'])
  assert r['applied_n']+r['diverted_n']==pytest.approx(r['distribution_org']+r['distribution_nh']+r['distribution_no'])
  assert abs(r['engine_water_residual'])<1e-8
 if mode:assert s.state['st_cum_diverted']>0

@pytest.mark.parametrize('nh,no,tn',[(50,20,60),(-1,0,60),(1,float('nan'),60)])
def test_invalid_species_are_rejected_before_any_commit(nh,no,tn):
 d,rows=example(speciation=1);rows[0].update(nh4_mg_l=nh,no3_mg_l=no,tn_mg_l=tn)
 with pytest.raises(ModelError):Session(d,rows,start_worker=False)

def test_available_root_water_does_not_impose_artificial_wet_soil_stress():
 d,rows=example(mode=0);s=Session(d,rows,start_worker=False)
 spec=specification(s,'node','water_balance');values={r['key']:r['value'] if r['value'] is not None else 0 for r in spec['inputs']}
 values.update(water_available=350,soil_evap=1,pot_trans=4,root_factor=.1,conductivity_mm=1,st_soil_water=340,soil_water_mm=10,rain_mm=0)
 values['p_root_water_mode']=1
 result=evaluate(s,dict(kind='node',id='water_balance',revision=s.revision,values=values))['outputs']
 assert result['actual_trans']==4 and result['water_stress']==1
 values['p_root_water_mode']=0
 assert evaluate(s,dict(kind='node',id='water_balance',revision=s.revision,values=values))['outputs']['actual_trans']==pytest.approx(.4)

def test_rain_growth_gate_and_target_are_actual_function_inputs():
 d,rows=example(mode=2,active_only=0);rows[0]['rain_mm']=250;s=run(d,rows[:1]);assert s.history[0]['soil_water_mm']==0 and s.history[0]['diverted_n']>0
 d,rows=example(mode=2,active_only=1);s=run(d,rows[:1]);assert s.history[0]['irrigation_active']==0 and s.history[0]['soil_water_mm']==0
 d,rows=example(mode=2,active_only=0);s=run(d,rows[:1]);assert s.history[0]['soil_water_mm']>0

def test_reapplying_settings_preserves_edited_functions_and_validates_ranges():
 d,rows=example(mode=1,max_load=5);next(n for n in d['nodes'] if n['id']=='irrigation_demand')['outputs']['irrigation_need_mm']['expr']='0'
 changed=configure(d,{'mode':2});assert changed['parameters']['p_irrigation_max_mm']['value']==5
 assert next(n for n in changed['nodes'] if n['id']=='irrigation_demand')['outputs']['irrigation_need_mm']['expr']=='0'
 with pytest.raises(ModelError):configure(d,{'target_theta':.01})

def test_calendar_rebuild_retains_no3_allocation_functions_and_independent_ledger():
 d,rows=example(mode=2,speciation=1);rebuilt=build_definition(d,example_plan('regrowth'));s=run(rebuilt,rows);assert abs(s.last_balance)<1e-8
 old=configure(default_definition(),{'mode':2,'speciation':1});managed=build_definition(old,example_plan());assert run(managed,rows).completed==len(rows)

def test_all_models_and_all_new_nodes_run_in_isolation_without_moving_clock():
 d,rows=example(mode=1,speciation=1);s=run(d,rows[:1]);before=copy.deepcopy(s.snapshot())
 for kind,ids in [('model',['adm1','hydrus','dndc','dssat','ledger']),('node',['source','irrigation_demand','irrigation_allocation'])]:
  for ident in ids:
   spec=specification(s,kind,ident);values={r['key']:r['value'] for r in spec['inputs']};assert all(v is not None for v in values.values())
   result=evaluate(s,dict(kind=kind,id=ident,revision=s.revision,values=values))
   assert all(abs(v)<1e-8 for v in result['balances'].values()),(ident,result['balances'])
 assert s.snapshot()==before

@pytest.mark.parametrize('flow',['prescribed','richards'])
def test_nitrate_pure_source_is_not_lost_in_either_transport_mode(flow):
 c=Config(flow_mode=flow,nx=8,nz=8,diffusivity=0,dispersivity=0,hydrolysis='0',nitrification='0',denitrification='0',uptake='0')
 p=Plume(c);row=dict(day=1,soil_org_in=0.,soil_nh_in=0.,soil_no_in=2.,bottom_drain=0.,temperature_c=20.,season_activity=0.,soil_water_mm=1.,rain_mm=0.,soil_evap=0.,pot_trans=0.,pet_mm=0.,q_l_d=40.,extra_water_l_d=0.,p_area=40.)
 p.advance(row,40);assert p.total_in==pytest.approx(.2);assert p.mass[2].sum()+p.leach==pytest.approx(.2);assert p.mass[0].sum()==p.mass[1].sum()==0
 bad={**row,'day':2,'soil_no_in':-1};before=copy.deepcopy(p.snapshot())
 with pytest.raises(ValueError):p.advance(bad,40)
 assert p.snapshot()==before

def test_restore_pause_seek_edit_and_area_scaling_with_controls():
 d,rows=example(mode=1,speciation=1,max_load=4);s=run(d,rows);case=s.export_case();restored=Session(start_worker=False);restored.restore_trajectory(case);assert restored.history==s.history
 restored.control('seek',4);restored.control('pause');assert not restored.running and restored.completed==4
 edit=copy.deepcopy(restored.model.definition);out=next(n for n in edit['nodes'] if n['id']=='irrigation_demand')['outputs']['irrigation_need_mm'];out['expr']='('+out['expr']+')*0.5';restored.replace_definition(edit,'current');restored.control('step_day');assert restored.completed==5 and not restored.error
 for factor in [.5,2]:
  z=copy.deepcopy(d);f=copy.deepcopy(rows);z['parameters']['p_area']['value']*=factor
  for r in f:r['q_l_d']*=factor;r['extra_water_l_d']*=factor
  for k in ['p_v1','p_v2','p_v3']:z['parameters'][k]['value']*=factor
  for k in z['mass_states']+['st_soil_cod','st_biomass']:z['states'][k]['value']*=factor
  other=run(z,f)
  for key in ['st_cum_crop','st_cum_gas','st_cum_leach','st_cum_diverted']:assert other.state[key]/factor==pytest.approx(s.state[key],abs=1e-8)

def test_comparison_aligns_common_prefix_and_uses_only_applied_no3():
 d,rows=example(mode=1,speciation=1,max_load=2);s=run(d,rows[:2]);p=Plume(Config(nx=8,nz=8))
 for row in s.history:p.advance(row,d['parameters']['p_area']['value'])
 report=compare(d,s.history,p.snapshot());assert report['day']==2 and report['aligned']
 assert all(abs(r['difference'])<1e-9 for r in report['metrics'] if r['key'] in ['applied_n','applied_nitrate','infiltration'])
 assert {f['id'] for f in report['factors']} >= {'reaction_laws','root_supply','hydrology','gas_accounting'}
 assert report['local_uptake']['actual_g_N_m2']<=report['local_uptake']['demand_g_N_m2']+1e-10

def test_legacy_nitrate_port_is_not_duplicated_or_reclassified_on_upgrade():
 d=default_definition();d['input_fields'].append(dict(key='nh4_mg_l',label='Measured ammonium',unit='mg N/L',default=0,min=0,max=1e5))
 for key in ['p_black_n_share','p_black_q_share','p_black_cod_share']:d['parameters'][key]['value']=0
 d['parameters'].pop('p_grey_org_frac');d['parameters']['p_legacy_no_fraction']=dict(value=.4,label='Synthetic legacy nitrate fraction',unit='1',min=0,max=1,model='adm1')
 nodes={n['id']:n for n in d['nodes']};nodes['source']['outputs']['grey_org']['expr']='q_l_d*(tn_mg_l-nh4_mg_l)*(1-p_legacy_no_fraction)/1000';nodes['source']['outputs']['grey_nh']['expr']='q_l_d*nh4_mg_l/1000'
 nodes['source']['outputs']['soil_no_in']=dict(expr='q_l_d*(tn_mg_l-nh4_mg_l)*p_legacy_no_fraction/1000',label='Synthetic nitrate',unit='g N',kind='nitrogen');nodes['soil_receive']['outputs']['no_pool']['expr']='st_soil_no+soil_no_in'
 rows=demo_forcing(2)
 for row in rows:row['nh4_mg_l']=20
 s=run(configure(d,{'speciation':0,'root_water':0}),rows)
 assert s.model.graph()['connection_check']['ready']
 assert s.history[0]['soil_no_in']==pytest.approx(6.4)
 assert abs(s.last_balance)<1e-8

def test_management_api_rejects_bad_settings_atomically_and_exports_dynamic_template(tmp_path,monkeypatch):
 from fastapi.testclient import TestClient
 from backend import app as module
 from openpyxl import load_workbook
 import io
 s=Session(build_definition(default_definition(),example_plan()),demo_forcing(4),start_worker=False);monkeypatch.setattr(module,'session',s);monkeypatch.setattr(module,'ROOT',tmp_path)
 with TestClient(module.app) as client:
  client.headers['X-Workbench-Token']=module.TOKEN
  current=client.get('/api/management').json();before=s.export_case()
  bad=client.post('/api/management/apply',json=dict(revision=current['revision'],settings=dict(target_theta=.01)));assert bad.status_code==422 and s.export_case()==before
  bad=client.post('/api/management/apply',json=dict(revision=current['revision'],settings=dict(speciation=1)));assert bad.status_code==422 and s.export_case()==before
  rows=copy.deepcopy(current['forcing'])
  for row in rows:row.update(nh4_mg_l=20,no3_mg_l=10)
  isolated=client.post('/api/management/isolate',json=dict(revision=current['revision'],settings=dict(mode=2,speciation=1),rows=rows));assert isolated.status_code==200,isolated.text
  assert s.export_case()==before
  applied=client.post('/api/management/apply',json=dict(revision=current['revision'],settings=dict(mode=2,speciation=1),rows=rows,recalculate=True));assert applied.status_code==200,applied.text
  assert applied.json()['snapshot']['completed']==4 and not applied.json()['snapshot']['running']
  template=client.get('/api/data/template.xlsx');assert template.status_code==200
  book=load_workbook(io.BytesIO(template.content),read_only=True);assert book.worksheets[0].max_column==11;assert any('NO' in str(c.value) or '硝态' in str(c.value) or 'Nitrate' in str(c.value) or 'nitrate' in str(c.value) for c in book.worksheets[0][1]);book.close()


def test_comparison_endpoint_reads_only_accepted_spatial_prefix():
 from fastapi import FastAPI
 from fastapi.testclient import TestClient
 from backend.spatial_api import register
 d,rows=example(mode=1,speciation=1);s=run(d,rows[:2]);app=FastAPI();register(app,s,dict(nx=8,nz=8,flow_mode='prescribed'))
 with TestClient(app) as c:
  spatial=c.get('/api/spatial').json();before=copy.deepcopy(s.export_case())
  for _ in range(2):
   report=c.get('/api/spatial/comparison');assert report.status_code==200
   assert report.json()['day']==spatial['day']==2
  assert s.export_case()==before
  assert c.get('/api/spatial').json()['history']==spatial['history']

def test_all_management_expressions_and_overview_typeset():
 from backend.notation import format_formula
 d,_=example()
 for node in d['nodes']:
  for key,output in node['outputs'].items():assert format_formula(output['expr'],key)['latex']
 assert format_formula(r'latex:I_t=\min(I_{available},I_{max},D_t)',mode='summary')['latex']
