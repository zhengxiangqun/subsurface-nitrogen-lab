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
        s=get_session()
        with s.lock:fields=[dict(f) for f in s.model.fields]
        from .default_model import INPUT_FIELDS
        if fields!=INPUT_FIELDS:
            import io
            from openpyxl import Workbook
            from openpyxl.utils import get_column_letter
            from openpyxl.worksheet.datavalidation import DataValidation
            book=Workbook();sheet=book.active;sheet.title='驱动数据（导入）' if language=='zh' else 'Driver data (import)'
            sheet.append([f['label']+' ['+f['unit']+']' for f in fields]);sheet.freeze_panes='B2'
            for i in range(365):sheet.append([i+1 if f['key']=='day' else None for f in fields])
            for col,f in enumerate(fields,1):
                letter=get_column_letter(col);sheet.column_dimensions[letter].width=24
                rule=DataValidation(type='whole' if f['key']=='day' else 'decimal',operator='between',formula1=str(f['min']),formula2=str(f['max']),allow_blank=True);rule.showErrorMessage=True;sheet.add_data_validation(rule);rule.add(f'{letter}2:{letter}366')
            notes=book.create_sheet('字段与作用' if language=='zh' else 'Fields and roles');notes.append(['key','label','unit','note'])
            for f in fields:notes.append([f['key'],f['label'],f['unit'],'NH4-N + NO3-N <= TN; species are mass as N' if f['key'] in ('nh4_mg_l','no3_mg_l') else 'Uses the active model definition'])
            output=io.BytesIO();book.save(output);book.close()
            return Response(output.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':f'attachment; filename=driver-input-{language}.xlsx'})
        path=ASSETS/f'driver-input-{language}.xlsx'
        if not path.is_file():raise ModelError('Driver workbook template is not installed')
        return FileResponse(path,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',filename=f'driver-input-{language}.xlsx')
    @app.get('/api/data/fields')
    def field_dictionary():
        s=get_session()
        with s.lock:
            return dict(fields=[{**f,'required':f.get('required',f['key'] in ('q_l_d','tn_mg_l')),'consumers':[s.model.nodes[n]['title'] for n in s.model.order if f['key'] in s.model.dependencies[n]]} for f in s.model.fields],scope='Daily numeric drivers; planting schedules and soil parameters are edited in their own model panels.')
