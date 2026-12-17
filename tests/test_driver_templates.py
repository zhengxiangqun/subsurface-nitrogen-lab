"""User entry templates must pass the real parser and physical engine unchanged."""
import base64,csv,io
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from backend import app as module
from backend.data_io import preview_file,map_records,csv_bytes
from backend.data_templates import template_rows,ASSETS
from backend.default_model import INPUT_FIELDS
from backend.engine import Session,ModelError

def test_blank_and_synthetic_csv_use_current_declared_fields_and_preserve_zero():
    fields=INPUT_FIELDS+[dict(key='measured_ph',label='pH',unit='1',default=7,min=0,max=14)]
    rows=template_rows(fields,'blank',3,366);assert [r['day'] for r in rows]==[366,367,368]
    assert rows[0]['q_l_d'] is None and rows[0]['measured_ph'] is None
    rows=template_rows(fields,'example',7);p=preview_file('sample.csv',base64.b64encode(csv_bytes(rows)).decode(),fields)
    mapped,defaults=map_records(p['records'],p['suggested'],fields=fields)
    assert mapped[0]['extra_water_l_d']==0 and mapped[0]['measured_ph']==7 and not defaults

@pytest.mark.parametrize('args',[('blank',0,1),('blank',7,3660),('bad',7,1),('example',3661,1)])
def test_invalid_template_requests_are_rejected(args):
    with pytest.raises(ModelError):template_rows(INPUT_FIELDS,*args)

def test_supplied_workbook_has_numeric_days_and_real_units_and_cannot_import_blanks():
    from openpyxl import load_workbook
    filename=next(ASSETS.glob('driver-input-*.xlsx'));raw=filename.read_bytes();book=load_workbook(io.BytesIO(raw),read_only=False,data_only=True)
    sheet=book.worksheets[0];assert sheet.max_row==366 and sheet.max_column==9
    assert sheet.cell(2,1).value==1 and sheet.cell(366,1).value==365
    assert sheet.cell(2,2).value is None and sheet.freeze_panes=='B2'
    assert len(sheet.data_validations.dataValidation)==9
    assert all('[' in c.value and ']' in c.value for c in sheet[1])
    book.close()
    # Parse with the workbook's declared language fields, regardless of this test package.
    from backend.default_model import INPUT_FIELDS as local_fields
    p=preview_file(filename.name,base64.b64encode(raw).decode(),local_fields)
    assert p['sheet_name'] in ('驱动数据（导入）','Driver data (import)') and p['rows']==365
    assert p['suggested']['q_l_d']['column']
    with pytest.raises(ModelError):map_records(p['records'],p['suggested'],fields=local_fields)

def test_unit_headers_match_only_declared_units_and_never_guess_m3_conversion():
    f=next(f for f in INPUT_FIELDS if f['key']=='q_l_d')
    p=preview_file('units.csv',base64.b64encode(f"{f['label']} [{f['unit']}],tn_mg_l\n400,60\n".encode()).decode())
    rows,_=map_records(p['records'],p['suggested']);assert rows[0]['q_l_d']==400
    p=preview_file('other-units.csv',base64.b64encode(f"{f['label']} [m³/d],tn_mg_l\n0.4,60\n".encode()).decode())
    assert not p['suggested']['q_l_d']['column']

def test_downloads_and_mapping_preview_preserve_main_case_and_synthetic_rows_compute(tmp_path,monkeypatch):
    session=Session(start_worker=False);monkeypatch.setattr(module,'session',session);monkeypatch.setattr(module,'ROOT',tmp_path)
    with TestClient(module.app) as c:
        c.headers['X-Workbench-Token']=module.TOKEN;before=c.get('/api/case/export').json()
        response=c.get('/api/data/template.csv?kind=example&days=7');assert response.status_code==200
        fields=c.get('/api/data/fields').json()['fields'];assert next(f for f in fields if f['key']=='q_l_d')['consumers']
        assert c.get('/api/data/template.xlsx').status_code==200
        assert c.get('/api/data/template.csv?days=0').status_code==422
        assert c.get('/api/case/export').json()==before
        preview=c.post('/api/data/preview',json=dict(filename='entered.csv',content=base64.b64encode(response.content).decode())).json()
        assert c.get('/api/case/export').json()==before
        applied=c.post('/api/data/apply',json=dict(upload_id=preview['upload_id'],mapping=preview['suggested'],mode='replace'));assert applied.status_code==200
        result=c.post('/api/control',json=dict(action='step_day')).json();assert result['history'][0]['feed_n']==24
