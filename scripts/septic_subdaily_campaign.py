"""Explicitly synthetic annual tank refinement; no external datasets are read."""
import sys,json,gzip,hashlib,time,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from backend.engine import Session
from backend.default_model import default_definition,demo_forcing
from backend.plant_management import build_definition,example_plan
from backend.septic import configure,prepare_rows,REQUIRED
from backend.septic_continuous import configure as continuous

def scenario(days=365):
 settings={k:.05 for k in REQUIRED};settings.update(total_volume_l=1200.,settle_fraction=.02,q10=2.,oxygen_per_n=4.57,cod_per_n=2.86)
 d=configure(build_definition(default_definition(),example_plan()),settings);rows=demo_forcing(days)
 for r in rows:
  for p,q,tn,nh,no,cod in [('bw',100.,100.,50.,5.,500.),('gw',200.,20.,5.,3.,200.)]:r.update({p+'_q_l_d':q,p+'_tn_mg_l':tn,p+'_nh4_mg_l':nh,p+'_no3_mg_l':no,p+'_cod_mg_l':cod})
  r['first_oxygen_g_d']=2.
  for i in range(1,4):r[f'tank{i}_temperature_c']=r['temperature_c']
 return d,prepare_rows(rows)
def dump(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8',newline='\n')
def main(out):
 out=Path(out);out.mkdir(parents=True,exist_ok=True);d,rows=scenario();dump(out/'synthetic_input.json',dict(definition=d,forcing=rows,provenance='SYNTHETIC ONLY; daily constant stream rates, seasonal demo weather, not calibrated'))
 results=[]
 for steps in [0,12,24,48,96,192,288]:
  start=time.monotonic();model=continuous(d,steps) if steps else d;s=Session(model,rows,start_worker=False);profiles=[];last_completed=0;maxsub=dict(N=0.,COD=0.,water_L=0.)
  while s.completed<len(rows):
   assert s._step(),s.error
   if s.completed>last_completed:
    last_completed=s.completed;sub=s.subdaily_run
    if sub:
     for r in sub.history:
      for a,b in [('N','n_residual'),('COD','cod_residual'),('water_L','water_residual_l')]:maxsub[a]=max(maxsub[a],abs(r[b]))
     profile=sub.snapshot(s.context)['profile'];v=s.history[-1]
     for a,b in [('field_water_l','field_water_l_d'),('field_n_g','field_n_g_d'),('field_cod_g','soil_cod_in')]:assert abs(math.fsum(x[a] for x in profile)-v[b])<1e-7,(steps,s.completed,a)
     if s.completed in (1,30,180,365):profiles.append(sub.snapshot(s.context))
  h=s.history;v=h[-1];total=lambda key:math.fsum(r[key] for r in h)
  liquid=sum(s.state[f'st_tank{i}_{k}'] for i in range(1,4) for k in ['org','nh','no']);codpool=sum(s.state[f'st_tank{i}_cod'] for i in range(1,4));codin=sum(r['q_l_d']*r['cod_mg_l']/1000 for r in rows)
  result=dict(steps=steps,scheme=model['septic']['exchange_scheme'],days=s.completed,seconds=time.monotonic()-start,raw_water_l=sum(r['q_l_d'] for r in rows),third_water_l=total('septic_water_out_step') if steps else total('septic_q3'),field_water_l=total('field_water_l_d'),diverted_water_l=total('diverted_water_l_d'),raw_n_g=total('feed_n'),third_n_g=total('out_org_3')+total('out_nh_3')+total('out_no_3'),field_n_g=total('field_n_g_d'),plant_uptake_g=total('crop_uptake'),harvest_g=total('harvest_export_n'),leach_g=total('leach_day'),tank_liquid_n_g=liquid,sludge_n_g=s.state['st_sludge'],pretreatment_gas_g=total('pretreatment_gas'),raw_cod_g=codin,third_cod_g=total('distribution_cod'),tank_cod_g=codpool,pretreatment_cod_consumed_g=sum(total(f'cod_gas_{i}') for i in range(1,4)),whole_cod_residual_g=v.get('system_cod_residual'),max_daily_n_error_g=max(abs(r['engine_n_residual']) for r in h),max_daily_water_error_mm=max(abs(r['engine_water_residual']) for r in h),max_substep_errors=maxsub,year_mean_third_tn=(total('out_org_3')+total('out_nh_3')+total('out_no_3'))*1000/sum(r['q_l_d'] for r in rows),end_pool_tn=v['tank_tn_3'])
  assert abs(result['raw_n_g']-liquid-result['sludge_n_g']-result['pretreatment_gas_g']-result['third_n_g'])<1e-6
  assert abs(codin-codpool-result['third_cod_g']-result['pretreatment_cod_consumed_g'])<1e-6
  dump(out/f'summary_{steps}.json',result)
  with gzip.open(out/f'case_{steps}.json.gz','wb') as f:f.write(json.dumps(s.export_case(),ensure_ascii=False,allow_nan=False).encode())
  dump(out/f'profiles_{steps}.json',profiles);results.append(result);dump(out/'annual_results.json',results);print(json.dumps(result),flush=True)
 keys=['third_n_g','third_cod_g','tank_liquid_n_g','pretreatment_gas_g','plant_uptake_g','leach_g','year_mean_third_tn']
 comparisons=[dict(coarse=a['steps'],fine=b['steps'],relative_change_percent={k:100*abs(a[k]-b[k])/max(abs(b[k]),1e-12) for k in keys}) for a,b in zip(results[1:],results[2:])]
 dump(out/'convergence.json',dict(scope='Tank temporal refinement with daily soil/crop interface; not whole-system time convergence',criterion='All selected annual outputs change <1% between finest pair; also inspect passive analytic test and conservation',comparisons=comparisons,finest_pair_passed=all(x<1 for x in comparisons[-1]['relative_change_percent'].values()),source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT/'backend').glob('*.py'))}))
if __name__=='__main__':main(sys.argv[1])
