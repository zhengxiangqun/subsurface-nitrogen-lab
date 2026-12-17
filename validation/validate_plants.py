"""Fresh, append-only crop/calendar and spatial inventory verification."""
from pathlib import Path
import argparse,copy,gzip,hashlib,json,math,sys,time
from datetime import datetime
REPO=Path(__file__).resolve().parents[1];sys.path.insert(0,str(REPO))
from backend.default_model import default_definition,demo_forcing
from backend.engine import Session
from backend.plant_management import build_definition,example_plan,catalog,TRAITS
from backend.spatial import Config,Plume

def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8',newline='\n')
def cases():
 for template in ('rotation','regrowth','perennial'):yield dict(id=template,plan=example_plan(template,'en'),days=365,spatial=True)
 for profile in catalog():
  p=example_plan('perennial' if profile['kind']=='perennial' else 'regrowth' if profile['kind']=='regrowth' else 'rotation','en');p['rows']=p['rows'][:1];r=p['rows'][0];r.update(plant=profile['id'],name=profile['name_en'],kind=profile['kind'],traits=profile['traits'],start_day=30,end_day=330,cuts=[dict(day=d,fraction=.8,export_fraction=.9) for d in (100,200,280)] if profile['kind']!='annual' else [])
  yield dict(id='species-'+profile['id'],plan=p,days=365)
 for delta in (-20,20):
  p=example_plan('rotation','en');p['cycle_days']=0
  for r in p['rows']:
   r['start_day']+=delta;r['end_day']+=delta
  yield dict(id='planting-shift-'+str(delta),plan=p,days=365)
 for template in ('regrowth','perennial'):
  p=example_plan(template,'en');p['rows'][0].update(seed_biomass=2,seed_n=.05)
  yield dict(id=template+'-two-year',plan=p,days=730)
 for label,changes in [('zero-N',dict(tn_mg_l=0.)),('high-N',dict(tn_mg_l=120.)),('cold',dict(temperature_c=-5.)),('warm',dict(temperature_c=30.)),('dry',dict(rain_mm=0.,extra_water_l_d=0.,q_l_d=80.)),('wet',dict(rain_mm=50.)),('zero-radiation',dict(solar_mj_m2_d=0.))]:yield dict(id='stress-'+label,plan=example_plan('perennial','en'),days=365,changes=changes)
 for trait,bounds in {k:(v[3],v[4]) for k,v in TRAITS.items()}.items():
  for side,value in zip(('low','high'),bounds):
   p=example_plan('regrowth','en');r=p['rows'][0];r['traits'][trait]=value
   if trait=='tbase' and value>=r['traits']['opt_temp']:r['traits']['opt_temp']=value+5
   if trait=='opt_temp' and value<=r['traits']['tbase']:r['traits']['tbase']=value-1
   if trait=='root_initial' and value>r['traits']['root_max']:r['traits']['root_max']=value
   if trait=='root_max' and value<r['traits']['root_initial']:r['traits']['root_initial']=value
   if trait=='min_canopy' and value>r['traits']['max_canopy']:r['traits']['max_canopy']=value
   if trait=='max_canopy' and value<r['traits']['min_canopy']:r['traits']['min_canopy']=value
   yield dict(id='trait-'+trait+'-'+side,plan=p,days=365)


def main():
 parser=argparse.ArgumentParser();parser.add_argument('--output-dir',type=Path,required=True);args=parser.parse_args();out=args.output_dir
 if out.exists():raise SystemExit('Fresh output directory required')
 out.mkdir(parents=True);(out/'cases').mkdir();started=time.perf_counter()
 files=list((REPO/'backend').glob('*.py'))+[Path(__file__).resolve()];hashes={f.relative_to(REPO).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
 write(out/'start.json',dict(started=datetime.now().astimezone().isoformat(),source_sha256=hashes,scope='Synthetic implementation/numerical verification, not field or cultivar calibration'))
 records=[];spatial_records=[]
 for case in cases():
  begin=time.perf_counter();result=dict(id=case['id'],requested_days=case['days'],passed=False);session=None
  try:
   d=build_definition(default_definition(),case['plan'],'en');forcing=demo_forcing(case['days'])
   if case['days']>365:forcing=[dict(r,temperature_c=20.) for r in forcing]
   for r in forcing:r.update(case.get('changes',{}))
   session=Session(d,forcing,start_worker=False);previous=session.initial_n;plant=0.;maxn=maxp=0.
   while session.completed<case['days']:
    assert session._step(),session.error
    if session.node_index!=0:continue
    r=session.history[-1];raw=forcing[r['day']-1];day=(raw['day']-1)%365+1 if case['plan']['cycle_days'] else raw['day']
    seed=0.
    for i,period in enumerate(case['plan']['rows'],1):
     if day==period['start_day'] and not (period['kind']=='perennial' and r['st_plant_slot']==i):seed=period['seed_n']*d['parameters']['p_area']['value']
    stock=sum(session.state[k] for k in d['mass_states']);n=math.fsum([previous,raw['q_l_d']*raw['tn_mg_l']/1000,seed,-stock,-r['gas_day'],-r['leach_day'],-r['harvest_export_n']])
    pn=math.fsum([plant,seed,r['crop_uptake'],-r['plant_n_new'],-r['plant_litter_n'],-r['plant_replaced_n'],-r['harvest_export_n'],-r['harvest_residue_n']])
    assert abs(n)<1e-8 and abs(pn)<1e-8 and min(session.state.values())>=-1e-8
    previous=stock;plant=r['plant_n_new'];maxn=max(maxn,abs(n));maxp=max(maxp,abs(pn))
   result.update(passed=True,days=session.completed,max_independent_daily_n_g=maxn,max_independent_daily_plant_n_g=maxp,final_state=session.state,post_day190_uptake_g=sum(r['crop_uptake'] for r in session.history[190:]),nodes=len(session.model.nodes),connected_parameters=session.model.graph()['connection_check']['parameters_connected'])
   if case.get('spatial'):
    for mode in ('richards','prescribed'):
     plume=Plume(Config(nx=8,nz=8,max_dt=.2,flow_mode=mode));previous=0.;maxres=0.
     for r in session.history:
      record=plume.advance(r,40);res=math.fsum([previous,record['input'],record['plant_input'],-record['stock'],-record['denitrification'],-record['leach'],-record['harvest_export']]);assert abs(res)<1e-8;assert plume.mass.min()>=-1e-10
      assert record['uptake']<=r['n_demand']*.1+1e-12
      maxres=max(maxres,abs(res));previous=record['stock']
     sr=dict(case_id=case['id'],mode=mode,days=len(plume.history),passed=True,max_independent_n_g=maxres,balance=plume.snapshot()['balance']);spatial_records.append(sr)
     with gzip.open(out/'cases'/(case['id']+'-'+mode+'.json.gz'),'wt',encoding='utf-8') as f:json.dump(dict(result=sr,drivers=session.history,spatial=plume.snapshot()),f,allow_nan=False)
     print(case['id'],mode,'passed',flush=True)
  except Exception as exc:result.update(error=str(exc),days=session.completed if session else 0)
  result['seconds']=time.perf_counter()-begin;write(out/'cases'/(case['id']+'.json'),result)
  if session:
   with gzip.open(out/'cases'/(case['id']+'.trajectory.json.gz'),'wt',encoding='utf-8') as f:json.dump(session.export_case(),f,allow_nan=False)
  records.append(result);print(case['id'],result['passed'],result.get('error',''),flush=True)
 unchanged=all(hashlib.sha256((REPO/f).read_bytes()).hexdigest()==v for f,v in hashes.items())
 report=dict(scope='Synthetic crop/calendar and separate 2-D soil/plant verification; no field calibration',cases=records,spatial=spatial_records,passed=all(r['passed'] for r in records) and unchanged,planned=len(records),passed_count=sum(r['passed'] for r in records),calculated_days=sum(r['days'] for r in records),spatial_days=sum(r['days'] for r in spatial_records),sources_unchanged_during_run=unchanged,source_sha256=hashes,seconds=time.perf_counter()-started)
 write(out/'report.json',report);print(dict(planned=len(records),passed=report['passed_count'],days=report['calculated_days'],spatial_days=report['spatial_days'],source_match=unchanged),flush=True)
 if not report['passed']:raise SystemExit(1)
if __name__=='__main__':main()
