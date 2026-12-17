"""Explicit blank/example driver files, using the active model's actual fields."""
from pathlib import Path
from .default_model import demo_forcing
from .data_io import csv_bytes
from .engine import ModelError

ASSETS=Path(__file__).resolve().parent/'assets'

def template_rows(fields,kind='example',days=7,start=1):
    if kind not in ('blank','example'):raise ModelError('Select blank or example template')
    if type(days) is not int or type(start) is not int or not 1<=days<=3660 or not 1<=start<=3660 or start+days-1>3660:raise ModelError('Template days must be consecutive within 1–3660')
    examples=demo_forcing(days)
    return [{f['key']:(start+i if f['key']=='day' else None if kind=='blank' else examples[i].get(f['key'],f['default'])) for f in fields} for i in range(days)]

def register(app,get_session,language='zh'):
    from fastapi.responses import Response,FileResponse
    @app.get('/api/data/template.xlsx')
    def workbook_template():
        path=ASSETS/f'driver-input-{language}.xlsx'
        if not path.is_file():raise ModelError('Driver workbook template is not installed')
        return FileResponse(path,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',filename=f'driver-input-{language}.xlsx')
    @app.get('/api/data/fields')
    def field_dictionary():
        s=get_session()
        with s.lock:
            return dict(fields=[{**f,'required':f['key'] in ('q_l_d','tn_mg_l'),'consumers':[s.model.nodes[n]['title'] for n in s.model.order if f['key'] in s.model.dependencies[n]]} for f in s.model.fields],scope='Daily numeric drivers; planting schedules and soil parameters are edited in their own model panels.')
