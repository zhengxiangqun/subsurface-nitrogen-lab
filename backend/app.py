""" Bound to local host only FastAPI Workspace; all research data remain in local directory . """
from __future__ import annotations
import copy
import json
import secrets
import threading
from datetime import datetime
from pathlib import Path
from contextlib import asynccontextmanager
from urllib.parse import urlparse
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from .default_model import INPUT_FIELDS, default_definition, demo_forcing
from .engine import Session, ModelError, CompiledModel
from .expressions import FormulaError
from .data_io import preview_file, map_records, csv_bytes
from .isolation import specification as isolation_spec, evaluate as isolation_evaluate

ROOT = Path(__file__).resolve().parents[1]
NITROGEN = ROOT.parent
TOKEN = secrets.token_urlsafe(24)
CURRENT = ROOT/'data/current_case.json'
if CURRENT.exists():
    saved = json.loads(CURRENT.read_text(encoding='utf-8'))
    session = Session(saved['definition'], saved['forcing'])
    session.revision = int(saved.get('revision',1))
    if saved.get('trajectory'):session.restore_trajectory(saved)
    session.dataset_name = saved.get('dataset_name',' Case saved on this machine ')
else:
    from .plant_management import build_definition,example_plan
    session = Session(build_definition(default_definition(),example_plan('rotation','en'),'en'))
uploads = {}
upload_lock = threading.Lock()


def persist_current(archive=False):
    """ Save edited, reproducible case; simulation trajectory explicitly exported and saved . """
    with session.lock:
        directory=ROOT/'data'
        directory.mkdir(exist_ok=True)
        path=directory/'current_case.json'
        if archive and path.exists():
            old=ROOT/'cases'
            old.mkdir(exist_ok=True)
            (old/(datetime.now().strftime('%Y%m%d-%H%M%S-')+secrets.token_hex(3)+'-previous.json')).write_bytes(path.read_bytes())
        temporary=path.with_suffix('.tmp')
        temporary.write_text(json.dumps(session.export_case(),ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
        temporary.replace(path)


@asynccontextmanager
async def lifespan(app):
    yield
    session.closed = True


app = FastAPI(title='Subsurface Nitrogen Lab', version='0.3.0', lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)
from .spatial import Config as SpatialConfig, Plume as SpatialPlume
from .spatial_api import register as register_spatial
from .notation import register as register_notation
register_notation(app)
from .native_water import register as register_native_water
register_native_water(app)
spatial_settings=register_spatial(app,session,saved.get('spatial_config',{}) if CURRENT.exists() else {},persist_current)
base_export=session.export_case
session.export_case=lambda:dict(base_export(),spatial_config=spatial_settings['get']())

def validate_spatial_case(case):
    try:
        config=SpatialConfig(**case.get('spatial_config',{}))
        if config.feedback_mode:
            from .feedback import FeedbackPlume
            return FeedbackPlume(config,case['definition'])
        return SpatialPlume(config)
    except (TypeError,ValueError) as exc:raise ModelError(str(exc)) from exc



@app.middleware('http')
async def local_access(request: Request, call_next):
    origin = request.headers.get('origin')
    if origin:
        parsed = urlparse(origin)
        if parsed.scheme != 'http' or parsed.hostname not in ('localhost','127.0.0.1') or parsed.port not in (8767,8768,8770,5173):
            return JSONResponse(dict(error=' Accepts requests only from the local workstation '), status_code=403)
    if request.method in ('POST','PUT','PATCH','DELETE'):
        if request.headers.get('x-workbench-token') != TOKEN:
            return JSONResponse(dict(error=' Workspace session changed; please refresh page '), status_code=403)
        length = request.headers.get('content-length')
        if length and int(length) > 12_000_000:
            return JSONResponse(dict(error=' Request size exceeds limit '), status_code=413)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.exception_handler(ModelError)
@app.exception_handler(FormulaError)
async def model_error(request, error):
    return JSONResponse(dict(error=str(error)), status_code=422)


def bootstrap():
    with session.lock:
        return dict(token=TOKEN, definition=session.model.definition, graph=session.model.graph(),
                    fields=session.model.fields, snapshot=session.snapshot(), root=str(ROOT),
                    capabilities=dict(editable_kernel=True, native_coupling=False,
                                      native={name:'Not bundled; separately licensed external verification required' for name in ('ADM1','HYDRUS','DNDC','DSSAT')}))


@app.get('/api/health')
def health():
    return dict(service='subsurface-nitrogen-lab', version='0.3.0')


@app.get('/api/bootstrap')
def boot():
    return bootstrap()


@app.get('/api/snapshot')
def snapshot():
    return session.snapshot()


@app.post('/api/control')
def control(body: dict):
    with session.lock:
        result=session.control(body.get('action'), body.get('value'))
        if body.get('action') in ('pause','step_day','seek','reset'):
            persist_current()
        return result


@app.get('/api/isolate/spec')
def isolate_spec(kind:str,id:str):
    return isolation_spec(session,kind,id)


@app.post('/api/isolate/run')
def isolate_run(body:dict):
    return isolation_evaluate(session,body)


@app.post('/api/scenario')
def scenario(body:dict):
    load=body.get('load')
    if type(load) not in (int,float) or not 0<load<=10000:
        raise ModelError(' Invalid distribution loading ')
    with session.lock:
        area=session.model.definition['parameters']['p_area']['value']
        rows=copy.deepcopy(session.forcing)
        for row in rows:
            makeup=load*area-row['q_l_d']
            if makeup<0:raise ModelError(' Target irrigation rate is less than the original wastewater flow; adjust area or loading. ')
            row['extra_water_l_d']=makeup
        session.import_rows(rows,f' Distribution Scenario  {load} L/(m²·d) ·  Raw wastewater nitrogen input maintained ')
        persist_current(archive=True)
    return session.snapshot()


@app.post('/api/definition')
def definition(body: dict):
    try:
        with session.lock:
            if 'revision' in body and body['revision']!=session.revision:
                raise ModelError(' Model modified in another view; refresh definition before applying ')
            session.replace_definition(body['definition'], body.get('restart','all'))
    except (KeyError, TypeError, AttributeError) as exc:
        raise ModelError(' Model definition format is incomplete : ' + str(exc)) from exc
    persist_current(archive=True)
    return bootstrap()


@app.post('/api/layout')
def layout(body: dict):
    if not isinstance(body.get('positions',{}),dict):raise ModelError('Graph positions must be an object')
    with session.lock:
        clean = {}
        for key, point in body.get('positions', {}).items():
            if key not in session.model.nodes and not key.startswith(('chip-','input-','output-')):
                continue
            if not isinstance(point, dict) or not all(type(point.get(k)) in (int,float) and abs(point[k])<1e6 for k in ('x','y')):
                raise ModelError(' Invalid graph coordinates ')
            clean[key] = dict(x=float(point['x']),y=float(point['y']))
        session.model.definition['layout'].update(clean)
        persist_current()
    return dict(saved=len(clean))


@app.post('/api/data/preview')
def preview(body: dict):
    session.control('pause')
    result = preview_file(body.get('filename',''), body.get('content',''), session.model.fields)
    ident = secrets.token_urlsafe(12)
    with upload_lock:
        if len(uploads) >= 5:
            uploads.pop(next(iter(uploads)))
        uploads[ident] = result
    return {k:v for k,v in result.items() if k!='records'} | dict(upload_id=ident)


@app.post('/api/data/apply')
def apply_data(body: dict):
    with upload_lock:
        upload = uploads.get(body.get('upload_id'))
    if not upload:
        raise ModelError(' Import preview expired; please reselect file ')
    append = body.get('mode') == 'append'
    with session.lock:
        rows, defaults = map_records(upload['records'], body.get('mapping',{}), len(session.forcing)+1 if append else 1, session.model.fields)
        session.import_rows(rows, upload['filename'], append)
        session.log(' Data mapping applied. Default items : '+(', '.join(defaults) if defaults else ' None '))
        persist_current(archive=True)
    return dict(snapshot=session.snapshot(),defaults=defaults)


@app.get('/api/data/template.csv')
def template(kind: str='example',days: int=7,start: int=1):
    from .data_templates import template_rows
    with session.lock:rows=template_rows(session.model.fields,kind,days,start)
    return Response(csv_bytes(rows), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition':f'attachment; filename=nitrogen-input-{kind}-{days}days.csv'})


@app.get('/api/data/current.csv')
def current_data():
    with session.lock:
        return Response(csv_bytes(session.forcing), media_type='text/csv; charset=utf-8')


@app.get('/api/results.csv')
def results():
    with session.lock:
        if not session.history:
            raise ModelError(' No complete daily results yet; run day-by-day or continuously first ')
        keys = sorted(set().union(*(row.keys() for row in session.history)))
        rows = [{k:row.get(k,'') for k in keys} for row in session.history]
    return Response(csv_bytes(rows), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition':'attachment; filename=nitrogen-process-results.csv'})


@app.get('/api/case/export')
def export_case():
    return JSONResponse(session.export_case(),headers={'Content-Disposition':'attachment; filename=nitrogen-case.json'})


@app.get('/api/netlist')
def netlist():
    with session.lock:
        return JSONResponse(dict(schema_version=1,graph=session.model.graph(),
                                 model_outputs=session.model.definition['model_outputs'],
                                 next_day_feedback=session.model.definition['commits']),
                            headers={'Content-Disposition':'attachment; filename=nitrogen-netlist.json'})


@app.post('/api/case/save')
def save_case(body: dict):
    case = session.export_case()
    case['saved_at'] = datetime.now().astimezone().isoformat()
    dest = ROOT/'cases'
    dest.mkdir(exist_ok=True)
    path = dest/(datetime.now().strftime('%Y%m%d-%H%M%S-')+secrets.token_hex(3)+'.json')
    path.write_text(json.dumps(case,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    session.log(' Model and input data saved as version : '+path.name)
    return dict(path=str(path),name=path.name)


@app.post('/api/case/import')
def import_case(body: dict):
    case = body.get('case',{})
    from .case_formats import validate_envelope
    validate_envelope(case)
    if not isinstance(case,dict):raise ModelError('Case must be an object containing definition and forcing')
    if body.get('resume') and case.get('trajectory'):
        try:validate_spatial_case(case)
        except (ValueError,TypeError) as exc:raise ModelError(str(exc)) from exc
        with session.lock:
            session.restore_trajectory(case)
            spatial_settings['reset'](case.get('spatial_config',{}))
            persist_current(archive=True)
        return bootstrap()
    try:
        model = CompiledModel(case['definition'])
        from .engine import validate_forcing
        rows = validate_forcing(case['forcing'],fields=model.fields)
        validate_spatial_case(case)
    except (KeyError,TypeError,AttributeError) as exc:
        raise ModelError(' Case must include definition and forcing') from exc
    with session.lock:
        session.running=False
        session.model=model
        session.forcing=rows
        session.revision+=1
        session.dataset_name=case.get('dataset_name',' Import case ')
        session.reset()
        spatial_settings['reset'](case.get('spatial_config',{}))
        persist_current(archive=True)
    return bootstrap()


@app.post('/api/demo')
def demo(body: dict):
    if body.get('restore_model'):
        session.replace_definition(default_definition())
    session.import_rows(demo_forcing(), ' Synthetic example-driven (not calibrated) ) ')
    persist_current(archive=True)
    return bootstrap()


#  Native Results Expose Only Read-Only Pages of Existing Verification Directories; No Arbitrary Local File Reading Allowed . 
@app.get('/native')
def native_notice():
    return JSONResponse(dict(message='Native ADM1/HYDRUS/DNDC/DSSAT binaries are not bundled. This is an editable process approximation; external native verification requires separately licensed installations.'))

from .results_export import register as register_results_export
register_results_export(app,lambda:session,lambda:spatial_settings,'en')
from .case_formats import register as register_case_formats
register_case_formats(app,'en')
from .data_templates import register as register_data_templates
register_data_templates(app,lambda:session,'en')
from .plant_api import register as register_plants
register_plants(app,lambda:session,persist_current,bootstrap,'en')

from .management import register as register_management
register_management(app,lambda:session,persist_current,bootstrap,'en')

from .septic import register as register_septic
register_septic(app,lambda:session,persist_current,bootstrap,'en')

FRONTEND = ROOT/'frontend/dist'
if FRONTEND.exists():
    app.mount('/', StaticFiles(directory=FRONTEND, html=True),name='frontend')
else:
    @app.get('/')
    def not_built():
        return JSONResponse(dict(message=' Frontend not yet implemented: at frontend directory execution npm run build'),status_code=503)
