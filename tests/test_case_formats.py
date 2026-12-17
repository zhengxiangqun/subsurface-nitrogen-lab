import copy
import pytest
from fastapi.testclient import TestClient
from backend import app as module
from backend.case_formats import example_case,preview_case,case_schema
from backend.engine import Session,CompiledModel,ModelError


def test_complete_example_is_self_contained_runs_and_survives_export_restore():
    case=example_case('en',7);assert case['schema_version']==1 and 'trajectory' not in case
    assert case['spatial_config']['flow_mode']=='richards' and case['definition']['plant_management']
    report=preview_case(case);assert report['sample']['feed_n']==24 and report['completed']==0
    original=Session(case['definition'],case['forcing'],start_worker=False)
    for _ in range(7):original.control('step_day')
    assert not original.error and abs(original.last_balance)<1e-8
    archive=copy.deepcopy(original.export_case());restored=Session(start_worker=False);restored.restore_trajectory(archive)
    assert restored.history==original.history and restored.state==original.state
    assert case_schema()['required']==['schema_version','definition','forcing']


@pytest.mark.parametrize('change',[lambda c:c.update(schema_version=2),lambda c:c.update(schema_version=True),lambda c:c['forcing'][0].pop('q_l_d'),lambda c:c['forcing'][0].update(day=2),lambda c:c['spatial_config'].update(vg_n=1),lambda c:c['definition']['nodes'][0]['outputs']['feed_n'].update(expr='unknown_variable')])
def test_invalid_preview_rejects_bad_format_fields_dates_spatial_or_formula(change):
    case=example_case();change(case)
    with pytest.raises(ModelError):preview_case(case)


def test_preview_does_not_replace_main_case_and_downloaded_template_can_be_applied(tmp_path,monkeypatch):
    s=Session(start_worker=False);s.control('step_day');monkeypatch.setattr(module,'session',s);monkeypatch.setattr(module,'ROOT',tmp_path)
    with TestClient(module.app) as c:
        c.headers['X-Workbench-Token']=module.TOKEN;before=c.get('/api/case/export').json()
        case=c.get('/api/case/template.json?days=7').json()
        assert c.get('/api/case/schema.json').json()['properties']['schema_version']['const']==1
        assert c.get('/api/case/template.json?days=0').status_code==422
        result=c.post('/api/case/preview',json={'case':case}).json();assert result['sample']['feed_n']==24
        assert c.get('/api/case/export').json()==before
        bad=copy.deepcopy(case);bad['forcing'][0]['q_l_d']=-1
        assert c.post('/api/case/preview',json={'case':bad}).status_code==422
        assert c.post('/api/case/import',json={'case':{'schema_version':2}}).status_code==422
        assert c.get('/api/case/export').json()==before
        assert c.post('/api/case/import',json={'case':case}).status_code==200
        assert c.post('/api/control',json={'action':'step_day'}).json()['history'][0]['feed_n']==24


def test_trajectory_preview_recomputes_and_rejects_tampering():
    case=example_case('en',3);s=Session(case['definition'],case['forcing'],start_worker=False);s.control('step_day')
    case=s.export_case();assert preview_case(case,True)['completed']==1
    assert preview_case(case,False)['completed']==0
    case['trajectory']['history'][0]['feed_n']*=2
    with pytest.raises(ModelError,match='differs'):preview_case(case,True)


def test_connected_driver_changes_its_real_function_and_downstream_calculation():
    case=example_case('en',2);definition=case['definition'];definition['input_fields'].append(dict(key='temperature_multiplier',label='Temperature multiplier',unit='1',default=1,min=0,max=3))
    source=next(n for n in definition['nodes'] if n['id']=='source');source['outputs']['t_factor']['expr']='('+source['outputs']['t_factor']['expr']+')*temperature_multiplier'
    model=CompiledModel(definition);assert 'temperature_multiplier' in model.expressions['t_factor'].dependencies and 'temperature_multiplier' not in model.unconnected_inputs
    result=[]
    for multiplier in (0,1):
        rows=copy.deepcopy(case['forcing'])
        for row in rows:row['temperature_multiplier']=multiplier
        s=Session(definition,rows,start_worker=False);s.control('step_day');assert not s.error and abs(s.last_balance)<1e-8
        result.append(s.history[-1])
    assert result[0]['t_factor']==0 and result[0]['hydrolyzed_1']==0 and result[1]['hydrolyzed_1']>0
