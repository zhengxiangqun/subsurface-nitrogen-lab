import base64
import copy
import io
import json
import pytest
from fastapi.testclient import TestClient
from backend.data_io import preview_file,map_records
from backend.engine import Session,ModelError
from backend.default_model import demo_forcing,default_definition
from backend import app as app_module


def encoded(s):return base64.b64encode(s.encode('utf-8-sig')).decode()


def test_csv_mapping_units_and_explicit_defaults():
    p=preview_file(' Chinese input .csv',encoded(' Day index , Flow Rate m3,TN\n1,0.4,60\n2,0.5,50\n'))
    rows,defaults=map_records(p['records'],{'day':{'column':'Day index'},'q_l_d':{'column':'Flow Rate m3','scale':1000},'tn_mg_l':{'column':'TN'}})
    assert rows[0]['q_l_d']==400 and rows[1]['q_l_d']==500
    assert defaults and rows[0]['rain_mm']==0


def test_excel_and_blank_cells():
    from openpyxl import Workbook
    wb=Workbook();sheet=wb.active;sheet.append(['day','q_l_d','tn_mg_l']);sheet.append([1,400,60]);sheet.append([2,400,None]);out=io.BytesIO();wb.save(out)
    preview=preview_file('test.xlsx',base64.b64encode(out.getvalue()).decode())
    assert preview['rows']==2
    with pytest.raises(ModelError,match='valid number'):
        map_records(preview['records'],preview['suggested'])


@pytest.fixture
def client(tmp_path,monkeypatch):
    s=Session(forcing=demo_forcing(4),start_worker=False)
    monkeypatch.setattr(app_module,'session',s)
    monkeypatch.setattr(app_module,'ROOT',tmp_path)
    with TestClient(app_module.app) as c:
        c.headers.update({'X-Workbench-Token':app_module.TOKEN})
        yield c


def test_api_real_calculation_save_import_roundtrip(client):
    boot=client.get('/api/bootstrap').json()
    assert len(boot['definition']['nodes'])==25
    result=client.post('/api/control',json={'action':'step_day'})
    assert result.status_code==200 and result.json()['completed']==1
    assert result.json()['trace']['source']['outputs']['feed_n']==24
    saved=client.post('/api/case/save',json={})
    assert saved.status_code==200
    exported=client.get('/api/case/export').json()
    imported=client.post('/api/case/import',json={'case':exported})
    assert imported.status_code==200 and imported.json()['snapshot']['completed']==0
    assert client.get('/api/case/export').json()['definition']==exported['definition']
    client.post('/api/control',json={'action':'step_day'})
    assert b'engine_n_residual' in client.get('/api/results.csv').content


def test_api_file_import_actually_changes_input_and_calculation(client):
    preview=client.post('/api/data/preview',json={'filename':'changed.csv','content':encoded('day,q_l_d,tn_mg_l\n1,200,100\n2,300,50\n')}).json()
    apply=client.post('/api/data/apply',json={'upload_id':preview['upload_id'],'mapping':preview['suggested'],'mode':'replace'})
    assert apply.status_code==200 and apply.json()['snapshot']['total']==2
    result=client.post('/api/control',json={'action':'step_day'}).json()
    assert result['history'][0]['feed_n']==20
    assert result['history'][0]['cum_input']==20


def test_api_editor_rejects_bad_graph_atomically(client):
    original=client.get('/api/case/export').json()['definition']
    edited=copy.deepcopy(original)
    edited['nodes'][0]['outputs']['feed_n']['expr']='unknown_data'
    response=client.post('/api/definition',json={'definition':edited})
    assert response.status_code==422
    assert client.get('/api/case/export').json()['definition']==original


def test_api_no_unauthorized_write_or_external_origin(client):
    assert client.post('/api/control',json={'action':'step_day'},headers={'X-Workbench-Token':'wrong'}).status_code==403
    assert client.post('/api/control',json={'action':'step_day'},headers={'Origin':'https://example.com'}).status_code==403


def test_graphical_rewire_changes_formula_and_downstream_result(client):
    original=client.get('/api/case/export').json()['definition']
    baseline=client.post('/api/control',json={'action':'step_day'}).json()['trace']['hydrolysis1']['outputs']['hydrolyzed_1']
    changed=copy.deepcopy(original)
    node=next(n for n in changed['nodes'] if n['id']=='hydrolysis1')
    #  Same data contract for graph drag lines: input rate p_hydrolysis Reconnect to. p_cod_decay. 
    node['outputs']['hydrolyzed_1']['expr']=node['outputs']['hydrolyzed_1']['expr'].replace('p_hydrolysis','p_cod_decay')
    result=client.post('/api/definition',json={'definition':changed,'restart':'all'})
    assert result.status_code==200
    graph=result.json()['graph']
    assert 'p_cod_decay' in graph['dependencies']['hydrolysis1']
    day=client.post('/api/control',json={'action':'step_day'}).json()
    assert not day['error'] and day['completed']==1
    t=day['trace']['hydrolysis1']
    assert t['outputs']['hydrolyzed_1']!=pytest.approx(baseline)


def test_all_parameters_and_output_pins_have_real_connections(client):
    boot=client.get('/api/bootstrap').json()
    check=boot['graph']['connection_check']
    assert check['ready'] and check['parameters_total']==check['parameters_connected']==45
    assert not boot['graph']['warnings']
    for key,source in check['output_origins'].items():
        assert key in next(n for n in boot['definition']['nodes'] if n['id']==source)['outputs']


def test_custom_importable_input_needs_actual_function_connection(client):
    definition=client.get('/api/case/export').json()['definition']
    definition['input_fields'].append(dict(key='measured_ph',label=' Measured value pH',unit='1',default=7,min=0,max=14))
    response=client.post('/api/definition',json={'definition':definition,'restart':'all'})
    assert response.status_code==200
    assert response.json()['graph']['connection_check']['unconnected_inputs']==['measured_ph']
    assert client.post('/api/control',json={'action':'step_node'}).status_code==422
    node=next(n for n in definition['nodes'] if n['id']=='nitrogen_available')
    node['outputs']['nh3_loss']['expr']='nh_nitr*(1-exp(-p_vol_rate*t_factor*clamp(measured_ph/7,0,2)))'
    wired=client.post('/api/definition',json={'definition':definition,'restart':'all'})
    assert wired.status_code==200 and wired.json()['graph']['connection_check']['ready']
    step=client.post('/api/control',json={'action':'step_day'})
    assert step.status_code==200 and step.json()['completed']==1


def test_isolation_api_uses_same_functions_and_preserves_progress(client):
    client.post('/api/control',json={'action':'step_day'})
    before=client.get('/api/snapshot').json()
    spec=client.get('/api/isolate/spec?kind=model&id=adm1').json()
    result=client.post('/api/isolate/run',json={'kind':'model','id':'adm1','revision':spec['revision'],'values':{f['key']:f['value'] for f in spec['inputs']}})
    assert result.status_code==200
    assert result.json()['outputs']['feed_n']==24
    assert len(result.json()['trace'])==11
    assert client.get('/api/snapshot').json()==before


def test_scene_scenario_is_same_session_and_keeps_raw_nitrogen(client):
    result=client.post('/api/scenario',json={'load':20})
    assert result.status_code==200 and result.json()['completed']==0
    state=client.post('/api/control',json={'action':'step_day'}).json()
    assert state['values']['feed_n']==24 and state['values']['soil_water_mm']==20
    exported=client.get('/api/case/export').json()
    assert all(r['extra_water_l_d']==400 for r in exported['forcing'])


def test_other_view_cannot_overwrite_a_newer_model_revision(client):
    case=client.get('/api/case/export').json()
    response=client.post('/api/definition',json={'definition':case['definition'],'revision':case['revision']})
    assert response.status_code==200
    stale=client.post('/api/definition',json={'definition':case['definition'],'revision':case['revision']})
    assert stale.status_code==422
    assert 'another view' in stale.json()['error']

def test_api_resumes_mixed_revisions_and_rejects_tampered_history(client):
    client.post('/api/control',json={'action':'step_day'})
    case=client.get('/api/case/export').json()
    definition=case['definition'];definition['parameters']['p_area']['value']=80
    assert client.post('/api/definition',json={'definition':definition,'restart':'current','revision':case['revision']}).status_code==200
    client.post('/api/control',json={'action':'step_day'})
    archive=client.get('/api/case/export').json()
    state=client.get('/api/snapshot').json()['state']
    client.post('/api/control',json={'action':'reset'})
    result=client.post('/api/case/import',json={'case':archive,'resume':True})
    assert result.status_code==200 and result.json()['snapshot']['completed']==2
    assert result.json()['snapshot']['state']==state
    archive['trajectory']['history'][0]['feed_n']*=2
    assert client.post('/api/case/import',json={'case':archive,'resume':True}).status_code==422
    assert client.get('/api/snapshot').json()['state']==state

def test_layout_persistence_and_exports_do_not_change_physical_state(client):
    client.post('/api/control',json={'action':'step_day'})
    before=client.get('/api/snapshot').json()
    point={'x':700,'y':250}
    result=client.post('/api/layout',json={'positions':{'chip-spatial-hydrolysis':point,'not-a-node':point}})
    assert result.status_code==200 and result.json()['saved']==1
    assert client.get('/api/case/export').json()['definition']['layout']['chip-spatial-hydrolysis']==point
    assert client.get('/api/snapshot').json()['state']==before['state']
    assert client.post('/api/layout',json={'positions':{'chip-spatial-hydrolysis':{'x':1e7,'y':2}}}).status_code==422
    assert client.get('/api/netlist').status_code==200
    assert client.get('/api/data/template.csv').status_code==200
    assert client.get('/api/data/current.csv').status_code==200
    assert client.get('/api/results.csv').status_code==200
