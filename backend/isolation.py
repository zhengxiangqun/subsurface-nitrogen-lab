""" Independent evaluation: reuse precompiled functions, explicitly specify external boundaries, without modifying the main session . """
import copy
from .engine import ModelError,finite


def specification(session,kind,ident):
    with session.lock:
        model=session.model
        if kind=='node':
            if ident not in model.nodes:raise ModelError(' Function module does not exist ')
            ids=[ident]
            title=model.nodes[ident]['title']
        elif kind=='model':
            info=next((m for m in model.definition['models'] if m['id']==ident),None)
            if not info:raise ModelError(' Model does not exist ')
            ids=[key for key in model.order if model.nodes[key]['model']==ident]
            title=info['title']
        else:raise ModelError(' Isolation range must be model or node')
        internal=set(ids)
        required=sorted({v for key in ids for v in model.dependencies[key] if model.producers.get(v) not in internal})
        sources={**session.forcing[min(session.completed,len(session.forcing)-1)],**session.state,
                 **{k:v['value'] for k,v in model.definition['parameters'].items()},**session.context,
                 'pi':__import__('math').pi,'initial_n':session.initial_n,'initial_cod':session.initial_cod}
        for variable in required:
            if variable in model.definition['parameters']:
                sources[variable]=model.definition['parameters'][variable]['value']
            producer=model.producers.get(variable)
            if producer in session.trace and variable not in sources:
                sources[variable]=session.trace[producer]['outputs'].get(variable)
        if kind=='node' and ident in session.trace:
            sources.update(session.trace[ident]['inputs'])
        sources.update({key:value['value'] for key,value in model.definition['parameters'].items()})
        return copy.deepcopy(dict(kind=kind,id=ident,title=title,revision=session.revision,
                                   nodes=ids,inputs=[dict(key=v,meta=model.variables[v],value=sources.get(v)) for v in required],
                                   outputs={v:model.variables[v] for key in ids for v in model.nodes[key]['outputs']}))


def evaluate(session,body):
    with session.lock:
        spec=specification(session,body.get('kind'),body.get('id'))
        if body.get('revision')!=session.revision:
            raise ModelError(' The main model definition has been modified; please refresh isolated inputs and re-evaluate ')
        supplied=body.get('values',{})
        if not isinstance(supplied,dict):raise ModelError('Isolated input values must be an object keyed by pin name')
        values={}
        for field in spec['inputs']:
            key=field['key'];value=supplied.get(key);meta=field['meta']
            if not finite(value) or abs(value)>1e12:
                raise ModelError(' Enter finite numeric values for required boundaries : '+key)
            if 'min' in meta and not meta['min']<=value<=meta['max']:
                raise ModelError(f'{key} Exceeds allowable range {meta["min"]} ~ {meta["max"]}')
            if meta.get('kind')=='state' and value<0:
                raise ModelError(' State input cannot be negative : '+key)
            values[key]=float(value)
        original=copy.deepcopy(values)
        trace={};subdaily=None
        for ident in spec['nodes']:
            model=session.model
            outputs={}
            if body['kind']=='model' and model.subdaily and ident in model.subdaily['members']:
                if subdaily is None:
                    from .subdaily import evaluate_domain
                    subdaily=evaluate_domain(model,values)
                trace[ident]=dict(title=model.nodes[ident]['title'],scope='Daily sum of transfers; final substep pool/instantaneous values',outputs={v:values[v] for v in model.nodes[ident]['outputs']})
                continue
            try:
                inputs={v:values[v] for v in model.dependencies[ident]}
                for variable in model.output_order[ident]:
                    value=model.expressions[variable].evaluate(values)
                    outputs[variable]=value
                    values[variable]=value
            except (KeyError,ValueError) as exc:
                raise ModelError(f' Independent evaluation at {model.nodes[ident]["title"]} Stop : {exc}') from exc
            trace[ident]=dict(title=model.nodes[ident]['title'],inputs=inputs,outputs=outputs)
        balances={}
        if body['kind']=='model':
            if body['id']=='adm1':
                before=sum(original.get(f'st_tank{i}_{k}',0) for i in range(1,4) for k in ('org','nh','no'))+original['st_sludge']
                balances['local_n_residual_g']=before+values['feed_n']-values['tank_liquid_n']-values['sludge_new']-values.get('distribution_org',values.get('soil_org_in',0))-values.get('distribution_nh',values.get('soil_nh_in',0))-values.get('distribution_no',values.get('soil_no_in',0))-values.get('pretreatment_gas',0)
            elif body['id']=='hydrus':balances['local_water_residual_mm']=values['water_residual']
            elif body['id']=='dndc':
                balances['local_n_residual_g']=values['org_pool']+values['nh_pool']+values['no_pool']-values['org_after']-values['nh_available']-values['no_available']-values['gas_day']+values.get('pretreatment_gas',0)
            elif body['id']=='dssat':balances['uptake_split_residual_g']=values['crop_uptake']-values['uptake_nh']-values['uptake_no']
        if body['kind']=='model' and body['id']=='dssat' and session.model.definition.get('plant_management'):
            balances['plant_n_residual_g']=original['st_plant_n']+values['planting_n']+values['crop_uptake']-values['plant_n_new']-values['plant_litter_n']-values['plant_replaced_n']-values['harvest_export_n']-values['harvest_residue_n']
        return dict(kind=spec['kind'],id=spec['id'],title=spec['title'],revision=session.revision,
                    inputs=original,outputs={v:values[v] for v in spec['outputs']},trace=trace,
                    balances=balances,subdaily=subdaily.snapshot(values) if subdaily else None,main_session_unchanged=True)
