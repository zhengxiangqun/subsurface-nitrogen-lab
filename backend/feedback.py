"""Daily explicit soil/plant/management feedback; scalar reference stays independent."""
import copy,math
import numpy as np
from .spatial import Plume
from .engine import CompiledModel
from .management import configure
from .expressions import Expression

RULES={
 'feedback_canopy':'min(canopy_potential,max(crop_min_canopy,st_canopy+(canopy_potential-st_canopy)*st_growth_factor))',
 'feedback_root':'min(root_potential,max(crop_root_initial,st_root_depth+max(0,root_potential-st_root_depth)*st_growth_factor))',
 'feedback_irrigation':'max(0,target_storage_mm-root_storage_mm-rain_mm*p_irrigation_rain_credit+irrigation_pet)',
}
PINS={'canopy_potential','root_potential','crop_min_canopy','crop_root_initial','st_canopy','st_root_depth','st_growth_factor','target_storage_mm','root_storage_mm','rain_mm','p_irrigation_rain_credit','irrigation_pet'}

class FeedbackPlume(Plume):
 def __init__(self,config,definition):
  super().__init__(config)
  if not definition.get('plant_management'):raise ValueError('Bidirectional mode requires a plant calendar')
  d=configure(definition,language=definition['plant_management'].get('language','zh'))
  if any(v['value'] for k,v in d['states'].items() if k in ('st_soil_org','st_soil_nh','st_soil_no','st_plant_n')):raise ValueError('Feedback currently requires zero initial soil and plant N; specify background through a validated initialization first')
  self.model=CompiledModel(d);self.crop_state={k:v['value'] for k,v in d['states'].items()};self.crop_state['st_growth_factor']=1.
  self.upstream_gas=0.
  self.raw_input=self.diverted=self.diverted_water=self.raw_water=0.
  self.initial_upstream=sum(v for k,v in self.crop_state.items() if k=='st_sludge' or (k.startswith('st_tank') and not k.endswith('_cod')))

 def advance(self,row,area):
  old={k:copy.deepcopy(v) for k,v in self.__dict__.items() if k not in ('model','history','rates')};history=self.history.copy()
  try:return self._feedback_day(row,area)
  except Exception:
   self.__dict__.update(old);self.history=history;raise

 def _feedback_day(self,row,area):
  c=self.config;d=self.model.definition;scale=c.width/area
  required={'day','q_l_d','tn_mg_l','cod_mg_l','temperature_c','rain_mm','pet_mm','solar_mj_m2_d','extra_water_l_d'}
  if not required<=row.keys():raise ValueError('Feedback isolation requires raw daily drivers, not soil boundary outputs')
  if any(type(row[k]) not in (int,float) or not math.isfinite(row[k]) for k in required):raise ValueError('Nonfinite raw feedback driver')
  if abs(d['parameters']['p_area']['value']-area)>1e-9:raise ValueError('Feedback area differs from circuit area')
  from .engine import validate_forcing
  validate_forcing([row],start=row['day'],fields=self.model.fields)
  if self.history and row['day']!=self.history[-1]['day']+1:raise ValueError('Feedback days must be consecutive')
  # Only declared raw drivers enter. Reference circuit intermediate values never overwrite feedback state.
  ctx={f['key']:row.get(f['key'],f['default']) for f in self.model.fields}
  ctx.update(self.crop_state);ctx.update({k:v['value'] for k,v in d['parameters'].items()});ctx.update(pi=math.pi,initial_n=0.,water_stress=1.)
  subdaily_run=None
  def get(key):
   nonlocal subdaily_run
   group=self.model.subdaily
   if key not in ctx and group and key in group['outputs'] and subdaily_run is None:
    for ident in group['members']:
     for dep in self.model.dependencies[ident]:
      if dep not in group['outputs']:get(dep)
    from .subdaily import evaluate_domain
    subdaily_run=evaluate_domain(self.model,ctx)
   if key not in ctx:
    expr=self.model.expressions[key]
    for dep in expr.dependencies:get(dep)
    ctx[key]=expr.evaluate(ctx)
   return ctx[key]
  ctx['root_potential']=get('root_growing');ctx['canopy_potential']=get('canopy_growing')
  for name,rule,potential in [('root_growing','feedback_root','root_potential'),('canopy_growing','feedback_canopy','canopy_potential')]:
   value=ctx[potential]
   for pin in Expression(getattr(c,rule)).dependencies:
    if pin not in ctx:get(pin)
   ctx[name]=Expression(getattr(c,rule)).evaluate(ctx) if get('season_activity')>0 else value
  depth=min(c.depth,get('root_growing'));weights=np.clip((depth-np.arange(c.nz)*self.dz)/self.dz,0,1)[:,None]*np.ones((1,c.nx))
  ctx['root_storage_mm']=float((self.water.theta*weights).sum()*self.dx*self.dz/c.width*1000)
  ctx['target_storage_mm']=get('p_irrigation_target_theta')*depth*1000
  get('irrigation_pet');ctx['irrigation_need_mm']=Expression(c.feedback_irrigation).evaluate(ctx)
  if not math.isfinite(ctx['irrigation_need_mm']) or ctx['irrigation_need_mm']<0:raise ValueError('Invalid feedback irrigation demand')
  for key in ['soil_org_in','soil_nh_in','soil_no_in','soil_water_mm','soil_evap','pot_trans','n_demand','plant_new','plant_litter_fraction','planting_n','harvest_remove_fraction','harvest_export_fraction']:get(key)
  ctx['plant_n_new']=0.
  # Demand is potential (water factor 1); accepted substep transpiration caps N uptake.
  if not 0<=ctx['canopy_growing']<=1 or not 0<=ctx['root_growing']<=get('crop_root_max'):raise ValueError('Feedback root/canopy outside physical bounds')
  ctx['_bidirectional']=1
  result=super().advance(ctx,area)
  actual_trans=result['water_transpiration']/c.width*1000
  water_factor=min(1.,actual_trans/max(ctx['pot_trans'],1e-12)) if ctx['pot_trans']>1e-12 else 1.
  ctx['water_stress']=water_factor;ctx['crop_uptake']=result['uptake']/scale
  # Re-evaluate downstream growth/harvest with accepted fluxes; keep daily event/root/canopy values.
  for key in ['growth_potential','n_demand','growth_actual','n_stress','plant_n_preharvest','biomass_preharvest','harvest_export_n','harvest_residue_n','harvest_biomass','plant_n_new','biomass_new']:ctx.pop(key,None)
  for state in ['st_biomass','st_root_depth','st_canopy','st_gdd','st_plant_slot','st_plant_age']:
   self.crop_state[state]=get(d['commits'][state])
  self.crop_state['st_plant_n']=self.plant_n/scale
  potential=get('solar_mj_m2_d')*get('crop_rue')*get('canopy_growing')*area*get('season_activity')*get('temperature_activity')
  factor=min(1.,get('growth_actual')/potential) if potential>1e-12 else 1.
  self.crop_state['st_growth_factor']=factor
  for state in d['states']:
   if state.startswith('st_tank') or state in ('st_sludge','st_septic_elapsed'):self.crop_state[state]=get(d['commits'][state])
  self.upstream_gas+=get('pretreatment_gas')*scale if d.get('septic') else 0.
  self.raw_input+=get('feed_n')*scale;self.diverted+=get('diverted_n')*scale;self.diverted_water+=get('diverted_water_l_d')*scale/1000
  self.raw_water+=(row['q_l_d']+row['extra_water_l_d'])*scale/1000+row['rain_mm']*c.width/1000
  water_residual=self.water.initial+self.raw_water-self.diverted_water-self.water.et-self.water.drain-float(self.water.theta.sum()*self.dx*self.dz)
  if abs(water_residual)>2e-7:raise ValueError('Feedback whole-system water balance failed')
  upstream=sum(v for k,v in self.crop_state.items() if k=='st_sludge' or (k.startswith('st_tank') and not k.endswith('_cod')))*scale
  residual=self.initial_upstream*scale+self.raw_input+self.plant_seed-upstream-float(self.mass.sum())-self.plant_n-self.gas-self.leach-self.harvest_export-self.diverted-self.upstream_gas
  if abs(residual)>1e-6:raise ValueError('Feedback whole-system nitrogen balance failed')
  result.update(feedback_root=depth,feedback_canopy=ctx['canopy_growing'],feedback_irrigation=ctx['irrigation_need_mm'],actual_trans_mm=actual_trans,feedback_water_factor=water_factor,feedback_growth_factor=factor,biomass=self.crop_state['st_biomass']/area,canopy=ctx['canopy_growing'],root=depth,applied_water_mm=ctx['soil_water_mm'],irrigation_need_mm=ctx['irrigation_need_mm'],root_storage_mm=ctx['root_storage_mm'],diverted_n=get('diverted_n')*scale,system_water_residual=water_residual,system_residual=residual)
  self.trace=result;self.drivers.update(actual_trans_mm=actual_trans,feedback_water_factor=water_factor)
  return result

 def snapshot(self):
  s=super().snapshot()
  scale=self.config.width/self.model.definition['parameters']['p_area']['value']
  upstream=sum(v for k,v in self.crop_state.items() if k=='st_sludge' or (k.startswith('st_tank') and not k.endswith('_cod')))*scale
  s['feedback']=dict(crop_state=self.crop_state.copy(),raw_input=self.raw_input,upstream_stock=upstream,upstream_gas=self.upstream_gas,diverted_n=self.diverted,diverted_water_m3=self.diverted_water,whole_system_residual=self.history[-1]['system_residual'] if self.history else 0.)
  s['scope']='Daily explicit bidirectional 2-D water/N–plant–irrigation feedback; independent of scalar reference; no same-day nonlinear plant iteration'
  return s
