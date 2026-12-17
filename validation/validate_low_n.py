"""Append-only extended vg_n=1.05 verification; independent daily ledgers."""
import gzip,hashlib,itertools,json,math,time
from dataclasses import asdict
import argparse,sys
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend import spatial

def stamp():return datetime.now().astimezone().isoformat()
def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8',newline='\n')
def driver(**kwargs):return dict(dict(day=1,soil_org_in=2.,soil_nh_in=3.,soil_water_mm=10.,rain_mm=0.,soil_evap=1.,pot_trans=2.,temperature_c=20.,season_activity=1.),**kwargs)
parser=argparse.ArgumentParser();parser.add_argument('--output-dir',type=Path);parser.add_argument('--days',type=int,default=30)
args=parser.parse_args()
if not 1<=args.days<=365:parser.error('days must be in [1,365]')
run=args.output_dir or ROOT/'validation/low_n_runs'/datetime.now().strftime('%Y%m%d-%H%M%S')
if run.exists():raise SystemExit('Fresh directory required; prior results must be retained')
run.parent.mkdir(parents=True,exist_ok=True)
run.mkdir();source={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'backend').glob('*.py')}
source['validation/validate_low_n.py']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
write(run/'start.json',dict(started=stamp(),source_sha256=source,scope='Synthetic numerical verification, not field calibration',parameter_n=1.05))
records=[]
cases=[]
for nx,bottom,dt in itertools.product((8,16),('free_drainage','closed'),(.2,.05)):
 cases.append(dict(id=f'n1.05-{nx}-{bottom}-dt{dt}',config=dict(nx=nx,nz=nx,vg_n=1.05,bottom_boundary=bottom,max_dt=dt),days=args.days,forcing='constant'))
for bottom in ('free_drainage','closed'):
 cases.append(dict(id=f'n1.05-wet-dry-{bottom}',config=dict(nx=16,nz=16,vg_n=1.05,bottom_boundary=bottom,max_dt=.2),days=args.days,forcing='wet-dry'))
 cases.append(dict(id=f'n1.05-production-{bottom}',config=dict(nx=40,nz=24,vg_n=1.05,bottom_boundary=bottom,max_dt=.1),days=args.days,forcing='constant'))
for case in cases:
 start=time.perf_counter();p=spatial.Plume(spatial.Config(**case['config']));wn=p.water.initial;nn=0.;maxw=maxn=0.;snapshots=[];rowlog=[]
 r=dict(case_id=case['id'],started=stamp(),config=asdict(p.config),forcing_pattern=case['forcing'],requested_days=case['days'],passed=False)
 try:
  for day in range(1,case['days']+1):
   row=driver(day=day)
   if case['forcing']=='wet-dry':row.update(soil_water_mm=30 if day<=4 else (10 if day>20 else 0),rain_mm=50 if day in (5,15) else 0,soil_evap=4,pot_trans=5)
   result=p.advance(row,40);rowlog.append(row)
   if day%5==0:print(case['id'],'day',day,flush=True)
   w=math.fsum([wn,(row['soil_water_mm']+row['rain_mm'])*p.config.width/1000,-result['water_et'],-result['water_drainage'],-result['water_stock']])
   n=math.fsum([nn,(row['soil_org_in']+row['soil_nh_in'])*p.config.width/40,-result['stock'],-result['denitrification'],-result['uptake'],-result['leach']])
   assert abs(w)<2e-7 and abs(n)<1e-8 and p.mass.min()>=-1e-10
   maxw=max(maxw,abs(w));maxn=max(maxn,abs(n));wn=result['water_stock'];nn=result['stock']
   snapshots.append(dict(day=day,water=p.water.snapshot(),nitrogen_mass_g=p.mass.tolist(),trace=result))
  r.update(passed=True)
 except Exception as exc:r.update(error=str(exc))
 r.update(days=len(p.history),seconds=time.perf_counter()-start,max_independent_water_residual_m3=maxw,max_independent_N_residual_g=maxn,final_water=p.water.snapshot()['balance'],final_nitrogen=p.snapshot()['balance'])
 write(run/(case['id']+'.json'),r)
 with gzip.open(run/(case['id']+'.history.json.gz'),'wt',encoding='utf-8') as f:json.dump(dict(result=r,forcing=rowlog,history=snapshots),f,allow_nan=False)
 records.append(r);print(r['case_id'],r['passed'],r['days'],r.get('error',''),flush=True)
unchanged=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==v for p,v in source.items())
write(run/'summary.json',dict(cases=records,planned=len(cases),passed=sum(r['passed'] for r in records),days=sum(r['days'] for r in records),sources_unchanged_during_run=unchanged,source_sha256=source))
if not unchanged or not all(r['passed'] for r in records):raise SystemExit(1)
