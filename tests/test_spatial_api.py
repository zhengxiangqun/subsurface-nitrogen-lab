import copy
from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend.engine import Session
from backend.default_model import demo_forcing
from backend.spatial_api import register

def test_spatial_shared_clock_pause_seek_hot_edit_and_atomic_config():
    session=Session(forcing=demo_forcing(5),start_worker=False)
    app=FastAPI();settings=register(app,session,{"flow_mode":"prescribed"})
    client=TestClient(app)
    assert client.get('/api/spatial').json()['day']==0
    session.control('step_day')
    one=client.get('/api/spatial').json()
    assert one['day']==1 and len(one['history'])==1
    session.control('pause')
    assert client.get('/api/spatial').json()==one
    session.control('step_day');assert client.get('/api/spatial').json()['day']==2
    session.control('seek',1)
    assert client.get('/api/spatial').json()['balance']==one['balance']
    area_edit=copy.deepcopy(session.model.definition)
    area_edit['parameters']['p_area']['value']=80
    session.replace_definition(area_edit,'current')
    assert client.get('/api/spatial').json()['balance']==one['balance']
    definition=copy.deepcopy(session.model.definition)
    definition['parameters']['p_black_n_share']['value']=.1
    session.replace_definition(definition,'all')
    session.control('step_day')
    edited=client.get('/api/spatial').json()
    assert edited['balance']['input']!=one['balance']['input']
    before=settings['get']()
    # Configuration validation is tested by direct handler because the small test app has no project exception middleware.
    import pytest
    with pytest.raises(ValueError):client.post('/api/spatial/config',json={**before,'theta':0})
    assert settings['get']()==before
    updated=client.post('/api/spatial/config',json={**before,'nitrification':'0'}).json()
    assert updated['day']==1 and updated['trace']['nitrification']==0

def test_spatial_isolation_leaves_main_history_unchanged():
    session=Session(forcing=demo_forcing(1),start_worker=False)
    app=FastAPI();register(app,session,{"flow_mode":"prescribed"});client=TestClient(app)
    row=dict(day=1,soil_org_in=1,soil_nh_in=2,bottom_drain=5,temperature_c=20,season_activity=1)
    result=client.post('/api/spatial/isolate',json={'rows':[row]}).json()
    assert result['day']==1 and abs(result['balance']['residual'])<1e-10
    assert session.completed==0
