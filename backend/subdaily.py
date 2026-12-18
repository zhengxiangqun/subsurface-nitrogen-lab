"""Repeat the actual editable graph in a subdaily compartment time domain.

No alternative reaction implementation lives here. Each member expression and
state-commit link is the same one exposed by the diagram and isolation API.
Only integrated transfer outputs are summed; pools and instantaneous values end
at the last substep. Daily observers execute after the group has finished.
"""
import copy,math

DOMAIN='septic_substep'

def compile_domain(model):
    definition=model.definition
    config=definition.get('septic',{}).get('subdaily')
    model.subdaily=None
    if not config:return
    from .engine import ModelError
    members=[k for k in model.order if model.nodes[k].get('time_domain')==DOMAIN]
    if not members:raise ModelError('Subdaily domain has no connected functions')
    parameter=config['steps_parameter'];steps=definition['parameters'][parameter]['value']
    if type(steps) not in (int,float) or not 1<=steps<=288 or steps!=int(steps):raise ModelError('Subdaily steps must be an integer from 1 to 288')
    outputs={v for k in members for v in model.nodes[k]['outputs']}
    states={s:v for s,v in definition['commits'].items() if v in outputs}
    if not all(f'st_tank{i}_{k}' in states for i in range(1,4) for k in ('org','nh','no','cod')):raise ModelError('Every tank state must commit inside the subdaily domain')
    # Condense the subdaily domain before ordering. This also catches a graph
    # that is acyclic at node level but would create an intra-day macro cycle.
    unit=lambda key:DOMAIN if key in members else key
    units=list(dict.fromkeys(unit(k) for k in model.order));dependencies={k:set() for k in units}
    for key in model.order:
        for v in model.dependencies[key]:
            producer=model.producers.get(v)
            if producer and unit(producer)!=unit(key):dependencies[unit(key)].add(unit(producer))
    remaining=set(units);order=[]
    while remaining:
        ready=[k for k in units if k in remaining and not dependencies[k]&remaining]
        if not ready:raise ModelError('Subdaily group feedback forms a same-day cycle; connect a previous-day state instead')
        for k in ready:
            order.extend(members if k==DOMAIN else [k]);remaining.remove(k)
    model.order=order
    model.subdaily=dict(members=members,outputs=outputs,states=states,steps=int(steps),start=order.index(members[0]),end=order.index(members[-1]),sums={v for k in members for v,m in model.nodes[k]['outputs'].items() if m.get('aggregation')=='sum'})

class SubdailyRun:
    def __init__(self,model,context):
        self.model=model;self.spec=model.subdaily;self.index=0;self.done=False
        self.start_states={s:context[s] for s in self.spec['states']}
        self.states=copy.deepcopy(self.start_states);self.total={};self.history=[]
        self.day=int(context.get('day',math.floor(context.get('st_septic_elapsed',0)+1e-9)+1));self.before_step=None

    def before(self,key,context):
        if key==self.spec['members'][0]:
            for v in self.spec['outputs']:context.pop(v,None)
            context.update(self.states)
            self.before_step=self.states.copy()

    def after(self,key,context):
        if key!=self.spec['members'][-1]:return False
        from .engine import ModelError
        new={s:context[v] for s,v in self.spec['states'].items()}
        if any(not math.isfinite(v) or v < -1e-10 for v in new.values()):raise ModelError('Invalid subdaily state; current day not committed')
        dt=context['septic_dt']
        if not math.isfinite(dt) or dt<=0:raise ModelError('Subdaily dt must be positive')
        for key in self.spec['sums']:
            if key.startswith(('out_','bw_','gw_','settle_','septic_gas_','cod_gas_')) and context[key]<-1e-10:raise ModelError('Negative physical substep transfer: '+key)
        old=self.before_step
        n0=sum(old[f'st_tank{i}_{k}'] for i in range(1,4) for k in ('org','nh','no'))
        n1=sum(new[f'st_tank{i}_{k}'] for i in range(1,4) for k in ('org','nh','no'))
        raw_n=sum(context[p+'_q_l_d']*context[p+'_tn_mg_l']/1000 for p in ('bw','gw'))*dt
        n_error=math.fsum((n0,raw_n,-n1,-sum(context[f'settle_{i}']+context[f'septic_gas_{i}'] for i in range(1,4)),-sum(context[f'out_{k}_3'] for k in ('org','nh','no'))))
        c0=sum(old[f'st_tank{i}_cod'] for i in range(1,4));c1=sum(new[f'st_tank{i}_cod'] for i in range(1,4))
        raw_cod=sum(context[p+'_q_l_d']*context[p+'_cod_mg_l']/1000 for p in ('bw','gw'))*dt
        cod_error=math.fsum((c0,raw_cod,-c1,-sum(context[f'cod_gas_{i}'] for i in range(1,4)),-context['out_cod_3']))
        water_in=(context['bw_q_l_d']+context['gw_q_l_d'])*dt
        water_out=context['septic_water_out_step']
        water_error=water_in-water_out
        if abs(context['septic_water_in_step']-water_in)>1e-6:raise ModelError('Reported substep inlet water differs from raw inlet')
        chamber_water=max(abs((context['bw_q_l_d']-context['black_q'])*dt),abs((context['black_q']+context['gw_q_l_d']-context['septic_q3'])*dt))
        if max(abs(n_error),abs(cod_error),abs(water_error),chamber_water)>1e-6:raise ModelError(f'Subdaily independent balance failed: N={n_error}, COD={cod_error}, water={water_error}')
        for v in self.spec['outputs']:
            self.total[v]=math.fsum((self.total.get(v,0.),context[v])) if v in self.spec['sums'] else context[v]
        self.index+=1;self.states=new
        self.history.append(dict(day=self.day,substep=self.index,time_day=new['st_septic_elapsed'],dt_day=dt,water_l=water_out,n_residual=n_error,cod_residual=cod_error,water_residual_l=water_error,**old,**{v:context[v] for v in self.spec['outputs']}))
        if self.index<self.spec['steps']:return False
        elapsed=new['st_septic_elapsed']-self.start_states['st_septic_elapsed']
        if abs(elapsed-1.)>1e-10:raise ModelError('Subdaily steps do not span exactly one simulation day')
        context.update(self.start_states);context.update(self.total)
        self.done=True
        return True

    def snapshot(self,context=None):
        profile=outlet_profile(self,context) if context and self.done and context.get('day')==self.day and 'application_fraction' in context else None
        return dict(profile=profile,day=self.day,completed_substeps=self.index,total_substeps=self.spec['steps'],complete=self.done,working_state=self.states.copy(),history=copy.deepcopy(self.history),scope='Substep integrated transfers; working states are not whole-day committed states')

def evaluate_domain(model,context):
    """Same loop for model isolation and the independent 2-D feedback session."""
    run=SubdailyRun(model,context)
    while not run.done:
        for key in run.spec['members']:
            run.before(key,context)
            for output in model.output_order[key]:context[output]=model.expressions[output].evaluate(context)
            run.after(key,context)
    return run


def outlet_profile(run,context):
    """Apply the actual day's allocation to the resolved upstream profile."""
    f=context['application_fraction'];extra=context['extra_water_l_d'];result=[]
    for r in run.history:
        water=r['water_l']+extra*r['dt_day'];nitrogen=sum(r['out_'+k+'_3'] for k in ('org','nh','no'))
        applied=water*f
        result.append(dict(day=r['day'],substep=r['substep'],time_day=r['time_day'],dt_day=r['dt_day'],third_water_l=r['water_l'],third_n_g=nitrogen,third_tn=nitrogen*1000/r['water_l'] if r['water_l'] else None,end_pool_tn=r['tank_tn_3'],field_water_l=applied,field_n_g=nitrogen*f,field_cod_g=r['out_cod_3']*f,field_tn=nitrogen*f*1000/applied if applied else None,application_fraction=f))
    return result
