import copy,csv,hashlib,io,json,zipfile
from dataclasses import asdict
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend import app as module
from backend.default_model import demo_forcing
from backend.engine import Session,ModelError
from backend.results_export import capture,build_files,spatial_tables,csv_data
from backend.spatial import Config
from backend.spatial_api import register


def empty_spatial():
    return {'export':lambda revision,ids:dict(config=asdict(Config()),data=None,day=0,reason='not_computed_or_stale')}


def read_csv(raw):return list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))


def test_frozen_export_uses_actual_historical_functions_units_and_zero_values():
    rows=demo_forcing(3);rows[1]['q_l_d']=rows[1]['tn_mg_l']=0
    s=Session(forcing=rows,start_worker=False);s.control('step_day')
    definition=copy.deepcopy(s.model.definition)
    source=next(n for n in definition['nodes'] if n['id']=='source');source['outputs']['feed_n']['label']='Changed input label'
    s.replace_definition(definition,'current');s.control('step_day')
    before=copy.deepcopy(s.export_case());frozen=capture(s,empty_spatial(),'en');s.control('step_day')
    files,meta=build_files(frozen,1,2)
    assert meta['completed_days']==2 and meta['exported_circuit_days']==2 and s.completed==3
    daily=read_csv(files['all_daily_values.csv']);assert float(daily[1]['feed_n'])==0 and float(daily[1]['q_l_d'])==0
    functions=read_csv(files['function_results.csv']);feed=[r for r in functions if r['direction']=='output' and r['variable_key']=='feed_n']
    assert feed[0]['variable_label']!=feed[1]['variable_label'] and feed[1]['variable_label']=='Changed input label'
    assert [int(r['revision']) for r in feed]==[1,2]
    assert all(r['unit']=='g N' for r in feed)
    assert any(r['direction']=='input' and r['variable_key']=='tn_mg_l' and float(r['value'])==0 for r in functions)
    restored=Session(start_worker=False);restored.restore_trajectory(json.loads(files['case.json']))
    assert restored.history==before['trajectory']['history']
    for name,digest in meta['files_sha256'].items():assert hashlib.sha256(files[name]).hexdigest()==digest
    dictionary=read_csv(files['variable_dictionary.csv']);assert len({(r['revision'],r['key']) for r in dictionary})==len(dictionary)


def test_partial_module_results_are_separate_from_committed_days_and_empty_results_rejected():
    s=Session(forcing=demo_forcing(2),start_worker=False)
    with pytest.raises(ModelError,match='No calculated'):build_files(capture(s,empty_spatial(),'zh'),1,0)
    s.control('step_node');frozen=capture(s,empty_spatial(),'zh');files,meta=build_files(frozen,1,0)
    assert meta['exported_circuit_days']==0 and meta['partial_day']==1 and meta['partial_module_count']==1
    assert read_csv(files['all_daily_values.csv'])==[]
    trace=read_csv(files['module_snapshot.csv']);assert trace and all(r['day']=='1' for r in trace)
    assert json.loads(files['current_observation.json'])['completed']==0


def test_spatial_export_reads_only_a_matching_completed_prefix_and_keeps_staggered_faces():
    s=Session(forcing=demo_forcing(2),start_worker=False);s.control('step_day')
    app=FastAPI();settings=register(app,s,asdict(Config(nx=8,nz=8,width=1.6,depth=1.6)))
    assert settings['export'](s.revision,[id(r) for r in s.history])['data'] is None
    with TestClient(app) as c:data=c.get('/api/spatial').json()
    assert data['day']==1
    frozen=capture(s,settings,'en');files,meta=build_files(frozen,1,1)
    assert meta['spatial_grid_day']==1 and len(read_csv(files['spatial_cells.csv']))==64
    cells=read_csv(files['spatial_cells.csv']);assert float(cells[0]['x_m'])==pytest.approx(.1) and float(cells[0]['depth_m'])==pytest.approx(.1)
    assert float(cells[0]['nitrate_aqueous_mg_N_l'])==data['concentration_mg_l'][2][0][0]
    faces=read_csv(files['spatial_fluxes.csv']);assert len(faces)==144
    assert [float(faces[0][k]) for k in ('x_m','depth_m','darcy_flux_m_d')]==[0.,pytest.approx(.1),data['water']['qx_m_d'][0][0]]
    first_z=next(r for r in faces if r['axis']=='z');assert float(first_z['depth_m'])==0 and float(first_z['x_m'])==pytest.approx(.1)
    # The circuit may advance while spatial cache lags. Export must not calculate day 2.
    s.control('step_day');new=capture(s,settings,'en');assert new['metadata']['spatial_day']==1
    files,meta=build_files(new,2,2);assert not read_csv(files['spatial_cells.csv']) and meta['spatial_grid_day'] is None
    assert not json.loads(files['spatial_result.json'])['available']
    definition=copy.deepcopy(s.model.definition);definition['parameters']['p_area']['value']=80;s.replace_definition(definition,'current')
    assert capture(s,settings,'en')['spatial'] is None
    assert frozen['metadata']['spatial_day']==1


def test_legacy_spatial_mode_leaves_uncomputed_hydraulic_fields_empty():
    c=asdict(Config(nx=6,nz=6));data=dict(config=c,day=1,water=None,concentration_mg_l=[[[0.]*6 for _ in range(6)] for _ in range(3)])
    cells,faces=spatial_tables(data);assert cells[0]['pressure_head_m']=='' and not faces
    assert cells[0]['water_content_m3_m3']==c['theta'] and cells[0]['ammonium_aqueous_mg_N_l']==0


def test_api_downloads_are_immutable_and_do_not_pause_or_replace_current_session(tmp_path,monkeypatch):
    s=Session(forcing=demo_forcing(3),start_worker=False);s.control('step_day');s.running=True
    monkeypatch.setattr(module,'session',s);monkeypatch.setattr(module,'spatial_settings',empty_spatial());monkeypatch.setattr(module,'ROOT',tmp_path)
    with TestClient(module.app) as c:
        c.headers['X-Workbench-Token']=module.TOKEN;before=copy.deepcopy(s.export_case())
        prepared=c.post('/api/results/prepare',json={}).json();assert prepared['running_at_capture'] and s.running
        assert s.export_case()==before
        key=prepared['export_id'];s.running=False;s.control('step_day')
        response=c.get('/api/results/download',params=dict(export_id=key,format='zip'));assert response.status_code==200
        with zipfile.ZipFile(io.BytesIO(response.content)) as z:
            meta=json.loads(z.read('manifest.json'));assert meta['completed_days']==1
            assert len(read_csv(z.read('all_daily_values.csv')))==1 and 'model_catalog.json' in z.namelist()
            for name,digest in meta['files_sha256'].items():assert hashlib.sha256(z.read(name)).hexdigest()==digest
            assert module.TOKEN.encode() not in response.content
        for fmt in ('json','daily','functions','spatial_cells','spatial_daily'):
            r=c.get('/api/results/download',params=dict(export_id=key,format=fmt));assert r.status_code==200
            if fmt=='json':assert isinstance(r.json()['daily_results'][0]['feed_n'],(int,float))
        for params in (dict(export_id=key,start=2,end=3),dict(export_id='missing'),dict(export_id=key,format='unknown')):
            assert c.get('/api/results/download',params=params).status_code==422
        assert s.completed==2 and s.model.definition==before['definition']


def test_snapshot_count_is_bounded_and_expired_or_evicted_handles_fail(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from backend import results_export
    clock=[1000.];monkeypatch.setattr(results_export,'time',SimpleNamespace(monotonic=lambda:clock[0]))
    s=Session(forcing=demo_forcing(1),start_worker=False);s.control('step_day')
    monkeypatch.setattr(module,'session',s);monkeypatch.setattr(module,'spatial_settings',empty_spatial())
    with TestClient(module.app) as c:
        c.headers['X-Workbench-Token']=module.TOKEN
        keys=[c.post('/api/results/prepare',json={}).json()['export_id'] for _ in range(3)]
        assert c.get('/api/results/download',params=dict(export_id=keys[0])).status_code==422
        assert c.get('/api/results/download',params=dict(export_id=keys[-1],format='daily')).status_code==200
        clock[0]+=601
        assert c.get('/api/results/download',params=dict(export_id=keys[-1],format='daily')).status_code==422


def test_text_formula_export_preserves_numeric_negative_and_zero_without_execution():
    row=read_csv(csv_data([dict(expr='-input',negative=-.25,zero=0)]))[0]
    assert row==dict(expr="'-input",negative='-0.25',zero='0')
