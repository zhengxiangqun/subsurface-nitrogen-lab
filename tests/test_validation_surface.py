"""All declared input/parameter bounds and malformed UI/API recovery cases."""
import copy
import pytest
from fastapi.testclient import TestClient
from backend import app as api
from backend.default_model import default_definition,demo_forcing
from backend.engine import Session

@pytest.fixture
def isolated_client(tmp_path,monkeypatch):
    session=Session(forcing=demo_forcing(3),start_worker=False)
    monkeypatch.setattr(api,'session',session);monkeypatch.setattr(api,'ROOT',tmp_path)
    with TestClient(api.app,raise_server_exceptions=False) as client:
        client.headers.update({'X-Workbench-Token':api.TOKEN})
        yield client,session

@pytest.mark.parametrize('key',list(default_definition()['parameters']))
def test_each_parameter_rejects_below_and_above_range_atomically(isolated_client,key):
    client,session=isolated_client;original=copy.deepcopy(session.model.definition)
    for limit in ('min','max'):
        changed=copy.deepcopy(original);meta=changed['parameters'][key]
        meta['value']=meta[limit]+(-1 if limit=='min' else 1)*max(1,abs(meta[limit])*.01)
        response=client.post('/api/definition',json=dict(definition=changed,revision=session.revision))
        assert response.status_code==422,response.text
        assert session.model.definition==original and session.completed==0

@pytest.mark.parametrize('key',[f['key'] for f in default_definition()['input_fields']])
def test_each_driver_rejects_out_of_range_without_replacing_data(isolated_client,key):
    client,session=isolated_client;original=copy.deepcopy(session.forcing)
    for limit in ('min','max'):
        case=client.get('/api/case/export').json();field=next(f for f in case['definition']['input_fields'] if f['key']==key)
        case['forcing'][0][key]=field[limit]+(-1 if limit=='min' else 1)*max(1,abs(field[limit])*.01)
        response=client.post('/api/case/import',json=dict(case=case))
        assert response.status_code==422,response.text
        assert session.forcing==original and session.completed==0

@pytest.mark.parametrize('path,body',[
    ('/api/layout',{'positions':None}),('/api/layout',{'positions':[]}),
    ('/api/case/import',{'case':None,'resume':True}),
    ('/api/case/import',{'case':[],'resume':True}),
    ('/api/isolate/run',{'kind':'node','id':'source','revision':1,'values':None}),
    ('/api/isolate/run',{'kind':'node','id':'source','revision':1,'values':[]}),
    ('/api/data/apply',{'upload_id':'missing','mapping':None}),
    ('/api/notation',{'items':[None,{},[],{'source':'a+b','lhs':[]}]}),
])
def test_malformed_editor_payload_returns_validation_error_and_preserves_state(isolated_client,path,body):
    client,session=isolated_client;before=copy.deepcopy(session.export_case())
    response=client.post(path,json=body)
    assert response.status_code in (200,422),response.text
    if path!='/api/notation':assert response.status_code==422,response.text
    assert session.export_case()==before

def test_completed_run_controls_remain_safe(isolated_client):
    client,s=isolated_client
    for _ in range(3):assert client.post('/api/control',json=dict(action='step_day')).status_code==200
    state=copy.deepcopy(s.state)
    for action in ('run','step_node','step_day','pause'):
        assert client.post('/api/control',json=dict(action=action)).status_code==200
        assert s.state==state and s.completed==3
    assert client.post('/api/control',json=dict(action='seek',value=2)).json()['completed']==2
    assert client.post('/api/control',json=dict(action='step_day')).json()['completed']==3
    assert s.state==state
