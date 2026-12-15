import copy,time
import numpy as np
import pytest
from backend.spatial import Config,Plume
from backend.water import Richards
from backend.coupled import transport,source_weights

def row(**kwargs):
    return dict(dict(day=1,soil_org_in=2.,soil_nh_in=3.,soil_water_mm=10.,rain_mm=0.,soil_evap=1.,pot_trans=2.,temperature_c=20.,season_activity=1.),**kwargs)

def config(**kwargs):return Config(**dict(dict(nx=8,nz=8,max_dt=.2),**kwargs))

def test_hydrostatic_equilibrium_closed_domain():
    w=Richards(config(bottom_boundary='closed'))
    w.h[:]=(np.arange(8)[:,None]+.5)*w.dz-3
    w.theta=w.properties(w.h)[0];old=w.h.copy()
    h,theta,qx,qz,_=w.step(np.zeros_like(w.h),.2)
    assert np.max(np.abs(h-old))<1e-12
    assert np.max(np.abs(qx))+np.max(np.abs(qz))<1e-13

def test_exact_saturated_darcy_uniform_column():
    w=Richards(config());w.h[:]=.1;w.theta=w.properties(w.h)[0]
    src=np.zeros_like(w.h);src[0]=w.c.ksat*w.dx
    h,theta,qx,qz,_=w.step(src,.1)
    assert h==pytest.approx(w.h,abs=1e-12)
    assert qz[1:]==pytest.approx(np.full_like(qz[1:],w.c.ksat),abs=1e-12)

def test_variable_storage_free_stream_concentration_preservation():
    p=Plume(config(diffusivity=0,dispersivity=0,retardation=1))
    w=p.water;old=w.theta.copy();source=.04*source_weights(p.config,p.dx,p.dz)
    _,theta,qx,qz,_=w.step(source,.1)
    p.mass[2]=old*w.volume*7.
    solute=np.zeros_like(p.mass);solute[2]=source*7
    transport(p,old,theta,qx,qz,.1,solute)
    assert p.mass[2]/(theta*w.volume)==pytest.approx(np.full_like(theta,7),abs=2e-8)

def test_pipe_wetting_lateral_flux_and_independent_ledgers():
    p=Plume(config())
    p.advance(row(),40);s=p.snapshot();q=np.array(s['water']['qx_m_d'])
    assert np.max(np.abs(q))>1e-4
    assert np.max(np.abs(q+q[:,::-1]))<1e-10
    assert abs(s['balance']['residual'])<1e-12
    assert abs(s['water']['balance']['residual'])<1e-8
    assert s['trace']['water_input']==pytest.approx(.04)

def test_bucket_drain_does_not_control_richards_flow_and_boundary_rewire_does():
    a=Plume(config());b=Plume(config());c=Plume(config(pipe_water_expr='rain_mm',rain_expr='soil_water_mm'))
    a.advance(row(bottom_drain=0),40);b.advance(row(bottom_drain=99999),40);c.advance(row(),40)
    assert a.snapshot()['water']==b.snapshot()['water']
    assert not np.allclose(a.water.h,c.water.h)
    assert a.snapshot()['hydraulic_dependencies']['pipe_water_expr']==['soil_water_mm']

def test_edited_hydraulic_and_local_moisture_functions_actually_compute():
    p=Plume(config(nitrification='0.1*water_saturation',conductivity='ksat*Se**3'))
    r=p.advance(row(),40)
    assert r['nitrification']>0
    assert p.snapshot()['rate_dependencies']['nitrification']==['water_saturation']
    baseline=Plume(config());baseline.advance(row(),40)
    assert not np.allclose(p.water.h,baseline.water.h)

def test_failed_coupled_day_restores_both_physics():
    p=Plume(config(nitrification='1/(temperature_c-20)'));before=p.snapshot()
    with pytest.raises(ValueError):p.advance(row(),40)
    assert p.snapshot()==before

def test_extreme_wet_dry_days_remain_conservative_and_nonnegative():
    p=Plume(config())
    for day in range(1,11):
        p.advance(row(day=day,soil_water_mm=50 if day<4 else 0,rain_mm=30 if day==5 else 0,soil_evap=8,pot_trans=5),40)
    assert p.mass.min()>=-1e-12
    assert abs(p.snapshot()['water']['balance']['residual'])<2e-7
    assert abs(p.snapshot()['balance']['residual'])<1e-10

def test_native_missing_binary_is_explicit_error(monkeypatch,tmp_path):
    from backend.native_water import run_column,status
    monkeypatch.setenv('HYDRUS_EXECUTABLE',str(tmp_path/'missing'))
    assert not status()['available']
    with pytest.raises(ValueError,match='unavailable'):run_column({'rows':[{'infiltration_mm':10}]})

def test_spatial_isolation_and_archive_migration():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from backend.engine import Session
    from backend.default_model import demo_forcing
    from backend.spatial_api import register
    from dataclasses import asdict
    session=Session(forcing=demo_forcing(2),start_worker=False)
    app=FastAPI();settings=register(app,session,asdict(config()));client=TestClient(app)
    result=client.post('/api/spatial/isolate',json={'rows':[row()]}).json()
    assert result['water'] and result['day']==1 and session.completed==0
    settings['reset']({'nx':8,'nz':8})
    assert settings['get']()['flow_mode']=='prescribed'

def test_invalid_initial_function_apply_and_reset_are_atomic():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from backend.engine import Session,ModelError
    from backend.spatial_api import register
    from dataclasses import asdict
    app=FastAPI();settings=register(app,Session(start_worker=False),asdict(config()))
    client=TestClient(app);before=settings['get']()
    bad={**before,'retention':'1'}
    with pytest.raises(ValueError):settings['reset'](bad)
    assert settings['get']()==before
    with pytest.raises(ModelError):client.post('/api/spatial/config',json=bad)
    assert settings['get']()==before
    result=client.post('/api/spatial/function',json={'function':'conductivity','values':{'ksat':.2,'Se':.5,'n':1.56}}).json()
    assert result['result']>0 and result['dependencies']==['Se','ksat','n']

def test_pause_is_responsive_while_spatial_replay_is_busy(monkeypatch):
    from threading import Event
    from concurrent.futures import ThreadPoolExecutor
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from backend.engine import Session
    from backend.spatial_api import register
    from dataclasses import asdict
    session=Session(start_worker=False);session.control('step_day')
    entered=Event();release=Event();original=Plume.advance
    def slow(self,*args):entered.set();release.wait(.6);return original(self,*args)
    monkeypatch.setattr(Plume,'advance',slow)
    app=FastAPI();register(app,session,asdict(config()));client=TestClient(app)
    with ThreadPoolExecutor() as pool:
        future=pool.submit(client.get,'/api/spatial');assert entered.wait(2)
        started=time.perf_counter();session.control('pause');elapsed=time.perf_counter()-started
        release.set();assert future.result().status_code==200
    assert elapsed<.15
