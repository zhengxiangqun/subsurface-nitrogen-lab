"""Replay/cache spatial branch against committed process history, never an animation clock."""
from dataclasses import asdict
from threading import RLock
from time import monotonic
import copy
from .spatial import Config,Plume
from .engine import ModelError
from .expressions import Expression
from .water import field_expression

def register(app,session,initial_config=None,on_change=lambda:None):
    # Pre-0.3 archives explicitly retain their old physics; new projects use Richards.
    initial=dict(initial_config or {})
    if initial and 'flow_mode' not in initial:initial['flow_mode']='prescribed'
    def make(config,definition=None):
        if config.feedback_mode:
            from .feedback import FeedbackPlume
            return FeedbackPlume(config,definition or session.model.definition)
        return Plume(config)
    lock=RLock();config=Config(**initial).validate();cache=make(config);identities=[];revision=None

    @app.get('/api/spatial')
    def spatial_snapshot():
        nonlocal cache,identities,revision
        with session.lock:
            rows=[{**session.forcing[i],**r} for i,r in enumerate(session.history)]
            current=[id(r) for r in session.history];current_revision=session.revision
            area=session.model.definition['parameters']['p_area']['value']
        with lock:
            if revision!=current_revision or identities!=current[:len(identities)]:
                cache=make(config);identities=[];revision=current_revision
            started=monotonic()
            for i in range(len(identities),len(current)):
                record=rows[i]
                try:cache.advance(record,record.get('p_area',area))
                except ValueError as exc:raise ModelError(str(exc)) from exc
                identities.append(current[i])
                if monotonic()-started>1.5:break
            return dict(cache.snapshot(),target_day=len(current),catching_up=len(identities)<len(current),process_revision=current_revision)

    @app.get('/api/spatial/comparison')
    def spatial_comparison():
        from .comparison import compare
        # Diagnostics read the accepted cache; they must not advance a second solver.
        with lock:view=copy.deepcopy(dict(cache.snapshot(),process_revision=revision))
        with session.lock:
            if view['process_revision']!=session.revision:raise ModelError('Revision changed; refresh comparison')
            definition=copy.deepcopy(session.model.definition);history=copy.deepcopy(session.history)
        return compare(definition,history,view)

    @app.post('/api/spatial/config')
    def spatial_config(body:dict):
        nonlocal config,cache,identities,revision
        try:new=Config(**body).validate()
        except (TypeError,ValueError) as exc:raise ModelError(str(exc)) from exc
        # Build the candidate fully before replacing the current configuration.
        with session.lock:
            session.running=False
            rows=[{**session.forcing[i],**r} for i,r in enumerate(session.history)]
            current=[id(r) for r in session.history];current_revision=session.revision
            area=session.model.definition['parameters']['p_area']['value']
        with lock:
            try:
                candidate=make(new)
                for row in rows:candidate.advance(row,row.get('p_area',area))
            except ValueError as exc:raise ModelError(str(exc)) from exc
            # Main clock can be paused/read while replay runs. Reject stale apply.
            if session.revision!=current_revision or [id(r) for r in session.history]!=current:raise ModelError('Process history changed during replay; retry the edit')
            config=new;cache=candidate;identities=current;revision=current_revision
            result=cache.snapshot()
        on_change()
        return result

    @app.post('/api/spatial/isolate')
    def spatial_isolate(body:dict):
        try:
            isolated=make(Config(**body.get('config',asdict(config))),body.get('definition'))
            rows=body.get('rows',[])
            if not isinstance(rows,list) or not 1<=len(rows)<=3660:raise ValueError('Supply 1 to 3660 daily driver rows')
            for row in rows:isolated.advance(row,body.get('area',40))
            return isolated.snapshot()
        except (TypeError,ValueError,KeyError) as exc:raise ModelError(str(exc)) from exc

    @app.post('/api/spatial/function')
    def spatial_function(body:dict):
        """Isolate a constitutive/rate/boundary function with explicit pins."""
        from dataclasses import asdict
        try:
            c=Config(**body.get('config',asdict(config))).validate();name=body.get('function')
            if name not in ('feedback_canopy','feedback_root','feedback_irrigation','retention','conductivity','water_stress','hydrolysis','nitrification','denitrification','uptake','pipe_water_expr','rain_expr','evaporation_expr','transpiration_expr'):raise ValueError('Select an editable spatial function')
            expr=Expression(getattr(c,name));values=body.get('values',{})
            result=field_expression(expr,values)
            return dict(function=name,expression=expr.text,dependencies=sorted(expr.dependencies),result=result.tolist(),scope='Pointwise mathematical function evaluation; complete flux/mass updates use the isolated coupled module')
        except (TypeError,ValueError,KeyError) as exc:raise ModelError(str(exc)) from exc

    def get_config():
        # Config objects are immutable after atomic replacement. A main-clock
        # pause must not wait for a long spatial replay to persist its archive.
        return asdict(config)
    def export_cached(expected_revision,expected_identities):
        """Read only: export completed spatial days from the same circuit prefix."""
        with lock:
            valid=revision==expected_revision and identities==expected_identities[:len(identities)] and len(identities)==len(cache.history)
            return dict(config=asdict(config),data=copy.deepcopy(cache.snapshot()) if valid and identities else None,
                        day=len(identities) if valid else 0,reason='ready' if valid and identities else 'not_computed_or_stale')
    def reset_config(body):
        nonlocal config,cache,identities,revision
        body=dict(body)
        if body and 'flow_mode' not in body:body['flow_mode']='prescribed'
        candidate_config=Config(**body).validate();candidate=make(candidate_config)
        with session.lock,lock:
            config=candidate_config;cache=candidate;identities=[];revision=None
    return dict(get=get_config,reset=reset_config,export=export_cached)
