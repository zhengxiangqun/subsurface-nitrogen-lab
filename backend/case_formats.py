"""Self-contained reproducible case formats and isolated import validation."""
from dataclasses import asdict
from .default_model import default_definition,demo_forcing
from .engine import Session,CompiledModel,ModelError,validate_forcing
from .plant_management import build_definition,example_plan
from .spatial import Config,Plume


def example_case(language='zh',days=7):
    if type(days) is not int or not 1<=days<=3660:raise ModelError('Case horizon must be 1–3660 days')
    candidate=Session(build_definition(default_definition(),example_plan('rotation',language),language),demo_forcing(days),start_worker=False)
    case=candidate.export_case();case.pop('trajectory')
    case['dataset_name']='合成完整案例示例（非实测）' if language=='zh' else 'Synthetic complete case example (not observed)'
    case['spatial_config']=asdict(Config())
    return case


def validate_envelope(case):
    if not isinstance(case,dict) or type(case.get('schema_version')) is not int or case['schema_version']!=1:raise ModelError('Case requires schema_version: 1')
    if not isinstance(case.get('definition'),dict) or not isinstance(case.get('forcing'),list):raise ModelError('Case requires definition and daily forcing')
    if any(not isinstance(row,dict) or not {'day','q_l_d','tn_mg_l'}<=row.keys() for row in case['forcing']):raise ModelError('Each forcing record requires day, q_l_d and tn_mg_l')


def preview_case(case,resume=False):
    validate_envelope(case)
    try:
        model=CompiledModel(case['definition'])
        rows=validate_forcing(case['forcing'],fields=model.fields)
        Plume(Config(**case.get('spatial_config',{})))
        candidate=Session(model.definition,rows,start_worker=False)
        if resume and case.get('trajectory'):candidate.restore_trajectory(case)
        completed=candidate.completed
        # Exercise the next day in an isolated session; this never advances the main clock.
        sample=None
        if completed<len(rows):
            candidate.control('step_day')
            if candidate.error:raise ModelError(str(candidate.error))
            sample={k:candidate.history[-1][k] for k in ('day','feed_n','engine_n_residual')}
        return dict(name=case.get('dataset_name','Imported case'),days=len(rows),nodes=len(model.nodes),models=len(model.definition['models']),fields=len(model.fields),parameters=len(model.definition['parameters']),completed=completed,mode='resume' if resume and case.get('trajectory') else 'restart',sample=sample,unconnected_inputs=model.unconnected_inputs,main_session_unchanged=True,scope='Circuit next-day calculation and archived circuit trajectory validation; spatial configuration validated, 2-D field is recomputed after import.')
    except (KeyError,TypeError,AttributeError,ValueError) as exc:
        raise ModelError('Case preview: '+str(exc)) from exc


def case_schema():
    meta=dict(type='object',required=['label','unit','value'],properties=dict(label=dict(type='string'),unit=dict(type='string'),value=dict(type='number')))
    return {
      '$schema':'https://json-schema.org/draft/2020-12/schema',
      'title':'Nitrogen workbench complete case, version 1','type':'object',
      'required':['schema_version','definition','forcing'],
      'properties':{
        'schema_version':{'const':1},'dataset_name':{'type':'string'},'revision':{'type':'integer','minimum':1},
        'definition':{'type':'object','required':['schema_version','name','scope','models','parameters','states','nodes','commits','mass_states','model_outputs','output_nodes','layout'],
          'properties':{'schema_version':{'const':1},'name':{'type':'string'},'scope':{'type':'string'},'models':{'type':'array','items':{'type':'object','required':['id','title']}},
            'input_fields':{'type':'array','maxItems':60,'items':{'type':'object','required':['key','label','unit','default','min','max']}},
            'parameters':{'type':'object','additionalProperties':meta},'states':{'type':'object','additionalProperties':meta},
            'nodes':{'type':'array','minItems':1,'maxItems':150,'items':{'type':'object','required':['id','model','title','function','description','principle','outputs'],'properties':{'outputs':{'type':'object','additionalProperties':{'type':'object','required':['expr','label','unit'],'properties':{'expr':{'type':'string'},'label':{'type':'string'},'unit':{'type':'string'}}}}}}},
            'commits':{'type':'object','additionalProperties':{'type':'string'}},'mass_states':{'type':'array','items':{'type':'string'}},'model_outputs':{'type':'object','additionalProperties':{'type':'array','items':{'type':'string'}}},'output_nodes':{'type':'array','items':{'type':'string'}},'layout':{'type':'object'},'plant_management':{'type':'object'}}},
        'forcing':{'type':'array','minItems':1,'maxItems':3660,'items':{'type':'object','required':['day','q_l_d','tn_mg_l'],'properties':{'day':{'type':'integer','minimum':1,'maximum':3660}},'additionalProperties':{'type':'number'}}},
        'spatial_config':{'type':'object','description':'Exported Config values; validated by the spatial solver.'},
        'trajectory':{'type':'object','required':['history','revision_definitions'],'properties':{'history':{'type':'array'},'revision_definitions':{'type':'object'}},'description':'Generated archive; restore recomputes all committed circuit days using historical definitions. Do not edit history manually.'}},
      'description':'Structural format reference. Executable formulas, units, graph cycles, ranges, calendars and balances are checked by the actual kernel.'}


def register(app,language='zh'):
    from fastapi.responses import JSONResponse
    @app.get('/api/case/template.json')
    def template(days:int=7):
        return JSONResponse(example_case(language,days),headers={'Content-Disposition':f'attachment; filename=nitrogen-complete-case-{language}-{days}days.json'})
    @app.get('/api/case/schema.json')
    def schema():return JSONResponse(case_schema(),headers={'Content-Disposition':'attachment; filename=nitrogen-case-schema.json'})
    @app.post('/api/case/preview')
    def preview(body:dict):return preview_case(body.get('case'),bool(body.get('resume')))
