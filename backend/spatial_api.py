"""Replay/cache spatial branch against committed process history, never an animation clock."""
from dataclasses import asdict
from threading import RLock
from .spatial import Config,Plume
from .engine import ModelError

def register(app,session,initial_config=None,on_change=lambda:None):
    lock=RLock();config=Config(**(initial_config or {})).validate();cache=Plume(config);identities=[];revision=None

    @app.get('/api/spatial')
    def spatial_snapshot():
        nonlocal cache,identities,revision
        with session.lock,lock:
            current=[id(r) for r in session.history]
            if revision!=session.revision or identities!=current[:len(identities)]:
                cache=Plume(config);identities=[];revision=session.revision
            area=session.model.definition['parameters']['p_area']['value']
            for i in range(len(identities),len(current)):
                record={**session.forcing[i],**session.history[i]}
                try:cache.advance(record,record.get('p_area',area))
                except ValueError as exc:raise ModelError(str(exc)) from exc
                identities.append(current[i])
            return cache.snapshot()

    @app.post('/api/spatial/config')
    def spatial_config(body:dict):
        nonlocal config,cache,identities,revision
        try:new=Config(**body).validate()
        except (TypeError,ValueError) as exc:raise ModelError(str(exc)) from exc
        # Build the candidate fully before replacing the current configuration.
        with session.lock,lock:
            session.running=False
            candidate=Plume(new)
            area=session.model.definition['parameters']['p_area']['value']
            try:
                for i,row in enumerate(session.history):candidate.advance({**session.forcing[i],**row},row.get('p_area',area))
            except ValueError as exc:raise ModelError(str(exc)) from exc
            config=new;cache=candidate;identities=[id(r) for r in session.history];revision=session.revision
            on_change()
            return cache.snapshot()

    @app.post('/api/spatial/isolate')
    def spatial_isolate(body:dict):
        try:
            isolated=Plume(Config(**body.get('config',{})))
            rows=body.get('rows',[])
            if not isinstance(rows,list) or not 1<=len(rows)<=3660:raise ValueError('Supply 1 to 3660 daily driver rows')
            for row in rows:isolated.advance(row,body.get('area',40))
            return isolated.snapshot()
        except (TypeError,ValueError,KeyError) as exc:raise ModelError(str(exc)) from exc

    def get_config():
        with lock:return asdict(config)
    def reset_config(body):
        nonlocal config,cache,identities,revision
        with session.lock,lock:
            config=Config(**body).validate();cache=Plume(config);identities=[];revision=None
    return dict(get=get_config,reset=reset_config)
