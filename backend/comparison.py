"""Explain two independently computed control volumes on a common time/area basis."""
import math

def compare(definition,history,spatial):
 day=min(len(history),spatial['day']);rows=history[:day];area=definition['parameters']['p_area']['value'];width=spatial['config']['width'];two=spatial['history'][:day]
 def total(items,keys):return math.fsum(r.get(k,0.) for r in items for k in keys)
 metrics=[]
 def add(key,unit,one,two_value):metrics.append(dict(key=key,unit=unit,process=one,spatial=two_value,difference=two_value-one))
 add('applied_n','g N/m²',total(rows,['soil_org_in','soil_nh_in','soil_no_in'])/area,total(two,['input'])/width)
 add('applied_nitrate','g N/m²',total(rows,['soil_no_in'])/area,total(two,['input_no3'])/width)
 for key,scalar,field in [('uptake','crop_uptake','uptake'),('harvest','harvest_export_n','harvest_export'),('gas','gas_day','denitrification'),('leach','leach_day','leach')]:add(key,'g N/m²',total(rows,[scalar])/area,total(two,[field])/width)
 if rows and two:
  last=rows[-1];end=two[-1]
  add('soil_stock','g N/m²',math.fsum(last.get(k,0) for k in ['soil_org_new','soil_nh_new','soil_no_new','soil_passive_new'])/area,end.get('soil_stock',end['stock'])/width)
  add('plant_stock','g N/m²',last.get('plant_n_new',0)/area,end.get('plant_stock',0)/width)
 if spatial.get('water'):
  add('infiltration','mm',total(rows,['soil_water_mm','rain_mm']),total(two,['water_input'])/width*1000)
  add('drainage','mm',total(rows,['bottom_drain']),total(two,['water_drainage'])/width*1000)
  add('evapotranspiration','mm',total(rows,['actual_evap','actual_trans']),total(two,['water_et'])/width*1000)
 expr={k:o['expr'] for n in definition['nodes'] for k,o in n['outputs'].items()};p=definition['parameters'];val=lambda k:p.get(k,{}).get('value')
 factors=[dict(id='hydrology',process='Well-mixed finite reservoir, daily ET then gravity flushing',spatial='Substepped 2-D Richards, local stress, signed Darcy advection and dispersion',kind='different_equations'),dict(id='control_volume',process=dict(depth_m=val('p_soil_depth'),initial_soil_n_g_m2=sum(s['value'] for k,s in definition['states'].items() if k.startswith('st_soil_') and k!='st_soil_water' and s['unit']=='g N')/area),spatial=dict(depth_m=spatial['config']['depth'],initial_soil_n_g_m2=0),kind='initial_and_boundary'),dict(id='reaction_laws',process={k:expr.get(k) for k in ['mineralization','nitrification','denitrification','nh3_loss']},spatial={k:spatial['config'][k] for k in ['hydrolysis','nitrification','denitrification']},kind='different_rates_and_limiters'),dict(id='root_supply',process=expr.get('n_supply'),spatial=spatial['config']['uptake'],kind='daily_accessible_fraction_vs_local_kinetics'),dict(id='demand_cap',process=expr.get('n_demand'),spatial='Shares circuit n_demand as a ceiling; local transport and uptake kinetics still limit actual uptake',kind='shared_cap_not_shared_result'),dict(id='gas_accounting',process='NH3 + nitrification N2O + denitrification',spatial='Nitrate denitrification only; no NH3 or separate nitrification N2O',kind='different_pathways'),dict(id='timing',process='Daily reaction -> uptake -> mixed flushing',spatial='Accepted water substep -> advection/dispersion -> editable reaction order',kind='operator_splitting')]
 return dict(day=day,process_target=len(history),spatial_target=spatial['day'],aligned=day==len(history)==spatial['day'],metrics=metrics,factors=factors,local_uptake=dict(demand_g_N_m2=total(two,['uptake_demand'])/width,kinetic_proposal_g_N_m2=total(two,['uptake_capacity'])/width,actual_g_N_m2=total(two,['uptake'])/width,root_exposure_g_N_d_m2=total(two,['root_mineral_exposure'])/width),scope='Read-only paired diagnostics; matching totals does not validate physics. Different control volumes are not added and no automatic calibration is performed.')
