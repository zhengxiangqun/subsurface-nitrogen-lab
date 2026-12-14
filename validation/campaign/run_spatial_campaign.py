"""Actually execute the English process circuit and 2-D branch for regional scenarios."""
import sys,json,math,time,argparse,shutil,hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]))
from backend.spatial import Plume
from backend.engine import Session
from run_campaign import cases,inputs

def run(case):
 start=time.perf_counter()
 try:
  definition,rows=inputs(case);session=Session(definition,rows,start_worker=False);plume=Plume();maximum=0.;minimum=0.;steps=0
  while session.completed<len(rows):
   if not session._step():raise ValueError(str(session.error))
   if session.node_index==0:
    row=session.history[-1];record=plume.advance({**rows[session.completed-1],**row},row['p_area'])
    maximum=max(maximum,abs(record['residual']));minimum=min(minimum,float(plume.mass.min()));steps+=record['substeps']
  expected=math.fsum((r['soil_org_in']+r['soil_nh_in'])*plume.config.width/r['p_area'] for r in session.history)
  balance=plume.snapshot()['balance']
  if abs(expected-balance['input'])>1e-8 or abs(balance['residual'])>1e-7 or minimum<0:raise ValueError('Spatial independent source/conservation/nonnegativity check failed')
  return dict(case_id=case['case_id'],region=case['site']['code'],passed=True,days=plume.snapshot()['day'],max_daily_n_residual=maximum,min_cell_mass=minimum,substeps=steps,balance=balance,seconds=time.perf_counter()-start,empirical_validation=False)
 except Exception as exc:return dict(case_id=case['case_id'],region=case['site']['code'],passed=False,error=str(exc))

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--name',default='spatial_national');ap.add_argument('--limit',type=int);ap.add_argument('--workers',type=int,default=4);args=ap.parse_args()
 selected=[c for c in cases() if c['load']==20 and c['tn']==30]
 if args.limit:selected=selected[:args.limit]
 folder=ROOT/'results'/args.name
 if folder.exists():raise SystemExit('Refuse to overwrite prior run')
 folder.mkdir();shutil.copytree(ROOT/'data/climate',folder/'climate')
 for case in selected:case['climate_dir']=str((folder/'climate').resolve())
 (folder/'cases.json').write_text(json.dumps(selected,ensure_ascii=False,indent=2),encoding='utf-8')
 source=folder/'source';source.mkdir()
 for p in (ROOT.parents[1]/'backend').glob('*.py'):shutil.copy2(p,source/p.name)
 for p in (ROOT/'reference_data.py',ROOT/'run_campaign.py',Path(__file__)):shutil.copy2(p,source/p.name)
 (folder/'manifest.json').write_text(json.dumps({p.relative_to(folder).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob('*') if p.is_file()},indent=2),encoding='utf-8')
 completed=[];start=time.perf_counter()
 with (folder/'results.jsonl').open('w',encoding='utf-8') as out,ProcessPoolExecutor(max_workers=args.workers) as pool:
  for future in as_completed([pool.submit(run,c) for c in selected]):
   result=future.result();completed.append(result);out.write(json.dumps(result)+'\n');out.flush()
   status=dict(total=len(selected),completed=len(completed),passed=sum(r['passed'] for r in completed),failed=sum(not r['passed'] for r in completed),seconds=time.perf_counter()-start)
   (folder/'status.json').write_text(json.dumps(status,indent=2),encoding='utf-8')
   if len(completed)%25==0:print(status,flush=True)
 summary=dict(**status,regions=len({r['region'] for r in completed}),spatial_days=sum(r.get('days',0) for r in completed),substeps=sum(r.get('substeps',0) for r in completed),max_daily_n_residual=max(r.get('max_daily_n_residual',0) for r in completed),all_passed=all(r['passed'] for r in completed),scope='34 reference climates x 3 hydraulic reference classes x 6 plant parameterizations at 20 L/m2/d and 30 mg N/L; same actual effluent and clock, separate spatial soil volume')
 (folder/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8');print(summary)
 return int(not summary['all_passed'])
if __name__=='__main__':raise SystemExit(main())
