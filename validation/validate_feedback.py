"""Synthetic full-year paired feedback comparison. No field data are read."""
import sys,json,gzip,math
from pathlib import Path
from dataclasses import asdict
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.feedback import FeedbackPlume
from backend.spatial import Plume,Config
from backend.engine import Session
from backend.default_model import default_definition,demo_forcing
from backend.management import configure
from backend.plant_management import build_definition,example_plan
out=Path(__file__).parent/'feedback';out.mkdir(exist_ok=True)
results=[]
for mode in [0,2]:
 d=configure(build_definition(default_definition(),example_plan()),dict(mode=mode,speciation=1,max_load=5))
 rows=demo_forcing(365)
 for i,r in enumerate(rows):r.update(q_l_d=400.,tn_mg_l=60.,nh4_mg_l=20.,no3_mg_l=10.,temperature_c=18+12*math.sin(2*math.pi*(i-80)/365),rain_mm=12. if i%9==0 else 0.,pet_mm=3.5,solar_mj_m2_d=16.,extra_water_l_d=0.)
 s=Session(d,rows,start_worker=False)
 while s.completed<365:assert s._step(),s.error
 for enabled in [0,1]:
  c=Config(nx=8,nz=12,feedback_mode=enabled);p=FeedbackPlume(c,d) if enabled else Plume(c)
  for r in s.history:p.advance(r,40)
  snap=p.snapshot();assert abs(snap['balance']['residual'])<1e-8
  if enabled:assert abs(snap['feedback']['whole_system_residual'])<1e-6
  record=dict(case_id=f'allocation_{mode}_feedback_{enabled}',days=365,definition=d,forcing=rows,config=asdict(c),history=p.history,balance=snap['balance'],feedback=snap.get('feedback'),max_water_residual=max(abs(r['water_residual']) for r in p.history))
  results.append(record);print(record['case_id'],'PASS',flush=True)
(out/'results.json.gz').write_bytes(gzip.compress(json.dumps(results,allow_nan=False).encode(),mtime=0))
(out/'summary.json').write_text(json.dumps([{k:v for k,v in r.items() if k not in ['history','definition','forcing']} for r in results],indent=2),encoding='utf-8')
