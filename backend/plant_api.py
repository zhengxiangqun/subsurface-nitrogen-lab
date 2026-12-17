"""Atomic calendar application and independent full-year calculation."""
import copy
from .plant_management import build_definition,catalog,example_plan,export_plan,TRAITS

def register(app,get_session,persist,bootstrap,language='zh'):
 from .engine import Session,ModelError
 def calculate(body,definition,rows,revision):
  try:new=build_definition(definition,body['plan'],language);candidate=Session(new,rows,start_worker=False)
  except (ValueError,KeyError,TypeError) as exc:raise ModelError('Plant calendar: '+str(exc)) from exc
  if type(body.get('recalculate',True)) is not bool:raise ModelError('recalculate must be boolean')
  candidate.revision=revision
  days=len(rows) if body.get('recalculate',True) else 0
  while candidate.completed<days:
   if not candidate._step():raise ModelError('Plant scenario failed: '+str(candidate.error))
  return candidate
 @app.get('/api/plants')
 def get_plants():
  s=get_session()
  with s.lock:return dict(enabled=bool(s.model.definition.get('plant_management')),revision=s.revision,plan=export_plan(s.model.definition) or example_plan('rotation',language),catalog=catalog(),traits=TRAITS,templates={k:example_plan(k,language) for k in ('rotation','regrowth','perennial')})
 @app.post('/api/plants/isolate')
 def isolate_plants(body:dict):
  s=get_session()
  with s.lock:
   if body.get('revision')!=s.revision:raise ModelError('Revision changed; reload calendar')
   definition=copy.deepcopy(s.model.definition);rows=copy.deepcopy(body.get('rows',s.forcing));revision=s.revision
  candidate=calculate({**body,'recalculate':True},definition,rows,revision)
  return dict(snapshot=candidate.snapshot(),definition=candidate.model.definition,plan=export_plan(candidate.model.definition),main_session_not_modified=True)
 @app.post('/api/plants/apply')
 def apply_plants(body:dict):
  s=get_session()
  with s.lock:
   if body.get('revision')!=s.revision:raise ModelError('Revision changed; reload calendar')
   definition=copy.deepcopy(s.model.definition);rows=copy.deepcopy(s.forcing);revision=s.revision;name=s.dataset_name
  # Invalid plans or failed calculations leave the main definition/state intact.
  candidate=calculate(body,definition,rows,revision+1);candidate.dataset_name=name
  with s.lock:
   if s.revision!=revision or s.forcing!=rows:raise ModelError('Inputs changed during calendar calculation; retry')
   candidate.model.definition['layout']=copy.deepcopy(s.model.definition['layout'])
   baseline=copy.deepcopy(s.history)
   s.restore_trajectory(candidate.export_case());s.baseline=baseline
  persist(archive=True)
  return bootstrap()
