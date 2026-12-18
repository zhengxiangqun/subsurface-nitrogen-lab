import copy,math
import pytest
from backend.feedback import FeedbackPlume
from backend.spatial import Config
from backend.default_model import default_definition,demo_forcing
from backend.plant_management import build_definition,example_plan
from backend.management import configure

def setup():
 d=configure(build_definition(default_definition(),example_plan()),dict(mode=2,speciation=1))
 rows=demo_forcing(90)
 for r in rows:r.update(nh4_mg_l=20.,no3_mg_l=10.)
 return d,rows

def test_actual_feedback_closes_system_and_water_and_plant_ledgers():
 d,rows=setup();p=FeedbackPlume(Config(nx=8,nz=8,feedback_mode=1),d)
 for r in rows:
  v=p.advance(r,40)
  assert abs(v['system_residual'])<1e-6 and abs(v['residual'])<1e-8
  assert abs(v['water_et']-v['water_transpiration']-v['water_evaporation'])<1e-12
  assert 0<=v['feedback_growth_factor']<=1 and 0<=v['feedback_water_factor']<=1
  assert p.crop_state['st_plant_n']*.1==pytest.approx(p.plant_n)
 assert p.history[-1]['canopy']>0 and p.history[-1]['biomass']>0

def test_failure_rolls_back_feedback_crop_water_soil_and_upstream():
 d,rows=setup();p=FeedbackPlume(Config(nx=8,nz=8,feedback_mode=1),d);p.advance(rows[0],40);before=copy.deepcopy(p.snapshot())
 with pytest.raises(ValueError):p.advance(rows[1],50)
 assert p.snapshot()==before

def test_zero_uptake_prevents_new_biomass_and_changes_next_root_canopy():
 d,rows=setup();a=FeedbackPlume(Config(nx=8,nz=8,feedback_mode=1),d);b=FeedbackPlume(Config(nx=8,nz=8,feedback_mode=1,uptake='0'),d)
 for r in rows:a.advance(r,40);b.advance(r,40)
 assert a.crop_state['st_biomass']>b.crop_state['st_biomass']==0
 assert a.history[-1]['canopy']>b.history[-1]['canopy']
 assert a.history[-1]['root']>b.history[-1]['root']

def test_invalid_modes_and_unknown_function_pins_rejected():
 with pytest.raises(ValueError):Config(feedback_mode=1,flow_mode='prescribed').validate()
 with pytest.raises(ValueError):Config(feedback_irrigation='unknown_pin').validate()


def test_api_pause_seek_replay_isolate_and_custom_functions_keep_main_unchanged():
 from fastapi import FastAPI
 from fastapi.testclient import TestClient
 from backend.engine import Session
 from backend.spatial_api import register
 from dataclasses import asdict
 d,rows=setup();main=Session(d,rows[:3],start_worker=False)
 while main.completed<3:assert main._step()
 app=FastAPI();register(app,main,asdict(Config(nx=8,nz=8)))
 with TestClient(app) as client:
  before=copy.deepcopy(main.export_case())
  config=asdict(Config(nx=8,nz=8,feedback_mode=1))
  result=client.post('/api/spatial/config',json=config);assert result.status_code==200,result.text
  assert result.json()['day']==3 and 'feedback' in result.json()
  assert main.export_case()==before and not main.running
  isolated=client.post('/api/spatial/isolate',json=dict(config=config,rows=rows[:3],area=40));assert isolated.status_code==200,isolated.text
  assert isolated.json()['history']==result.json()['history']
  config['feedback_irrigation']='max(0,target_storage_mm-root_storage_mm-rain_mm*p_irrigation_rain_credit+irrigation_pet)*0.5'
  assert client.post('/api/spatial/config',json=config).status_code==200
  point=client.post('/api/spatial/function',json=dict(config=config,function='feedback_irrigation',values=dict(target_storage_mm=50,root_storage_mm=30,rain_mm=5,p_irrigation_rain_credit=1,irrigation_pet=3)))
  assert point.status_code==200 and point.json()['result']==9
  main.control('seek',1);assert client.get('/api/spatial').json()['day']==1
  assert main.completed==1 and not main.running
