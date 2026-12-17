"""Plant-event coupling for the separate 2-D downstream control volume.

Management fractions/thermal demand share the process clock. Plant nitrogen is
an independent spatial inventory: scalar crop losses are never added twice.
"""
import math
import numpy as np

FIELDS=('plant_new','plant_litter_fraction','planting_n','harvest_remove_fraction','harvest_export_fraction','n_demand','root_growing')

def managed(row):return 'plant_n_new' in row

def roots(row,c,dz):
 if not managed(row):return ((np.arange(c.nz)+.5)*dz<c.root_depth)[:,None]*np.ones((1,c.nx))
 depth=row['root_growing']
 return np.clip((min(c.depth,depth)-np.arange(c.nz)*dz)/dz,0,1)[:,None]*np.ones((1,c.nx))

def limit_uptake(proposal,row,scale,already):
 if managed(row):
  amount=float(proposal.sum());left=max(0.,row['n_demand']*scale-already)
  if amount>left and amount>0:proposal=proposal*(left/amount)
 return proposal

def advance(p,row,area,core):
 for key in FIELDS:
  if key not in row or type(row[key]) not in (int,float) or not math.isfinite(row[key]) or row[key]<0:raise ValueError('Invalid managed spatial driver: '+key)
 for key in ('plant_new','plant_litter_fraction','harvest_remove_fraction','harvest_export_fraction'):
  if row[key]>1:raise ValueError('Managed fraction outside [0,1]')
 if row['harvest_export_fraction']>row['harvest_remove_fraction']+1e-12:raise ValueError('Export cannot exceed removed plant inventory')
 if not math.isfinite(area) or area<=0:raise ValueError('Positive management area required')
 p.plant_managed=True;scale=p.config.width/area
 initial=float(p.mass.sum())+p.plant_n;old_plant=p.plant_n
 returned=old_plant if row['plant_new']>0 else 0.
 remaining=old_plant-returned;litter=remaining*row['plant_litter_fraction'];remaining-=litter
 seed=row['planting_n']*scale
 # Even source-free dormant turnover is explicit organic N, not mineral N.
 weight=np.ones_like(p.mass[0]);weight/=weight.sum()
 p.mass[0]+=(returned+litter)*weight
 result=core(row,area)
 preharvest=remaining+seed+result['uptake'];removed=preharvest*row['harvest_remove_fraction'];exported=preharvest*row['harvest_export_fraction'];residue=removed-exported
 p.plant_n=preharvest-removed;p.plant_seed+=seed;p.harvest_export+=exported;p.plant_residue+=returned+litter+residue
 p.mass[0]+=residue*weight
 soil=float(p.mass.sum());stock=soil+p.plant_n
 residual=math.fsum((initial,result['input'],seed,-stock,-result['denitrification'],-result['leach'],-exported))
 if abs(residual)>1e-8*max(1,p.total_in+p.plant_seed) or p.plant_n< -1e-10:raise ValueError('Managed 2-D soil/plant N balance failed')
 result.update(stock=stock,soil_stock=soil,total_stock=stock,plant=p.plant_n,plant_stock=p.plant_n,plant_input=seed,harvest_export=exported,returned_residue=returned+litter+residue,residual=residual,effective_root_depth=min(p.config.depth,row['root_growing']),uptake_demand=row['n_demand']*scale)
 p.drivers.update({key:row[key] for key in FIELDS})
 return result
