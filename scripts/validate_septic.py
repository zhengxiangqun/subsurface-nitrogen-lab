"""Artificial two-stream annual campaign. No field files are read."""
import copy,csv,gzip,hashlib,json,math,sys
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from backend.default_model import default_definition,demo_forcing
from backend.plant_management import build_definition,example_plan
from backend.engine import Session
from backend.septic import configure,prepare_rows,REQUIRED
from backend.feedback import FeedbackPlume
from backend.spatial import Config

def main():
 stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ');out=ROOT/'validation/septic'/stamp;out.mkdir(parents=True)
 settings={k:.05 for k in REQUIRED};settings.update(total_volume_l=1200.,settle_fraction=.02,q10=2.,oxygen_per_n=4.57,cod_per_n=2.86)
 d=configure(build_definition(default_definition(),example_plan()),settings,language='en')
 base=demo_forcing(365)
 for r in base:
  for p,q,tn,nh,no,cod in [('bw',100.,100.,50.,5.,500.),('gw',200.,20.,5.,3.,200.)]:r.update({p+'_q_l_d':q,p+'_tn_mg_l':tn,p+'_nh4_mg_l':nh,p+'_no3_mg_l':no,p+'_cod_mg_l':cod})
  r['first_oxygen_g_d']=2.
  for i in range(1,4):r[f'tank{i}_temperature_c']=r['temperature_c']
 summaries=[];comparisons=[]
 for name in ['seasonal','cold5','warm30','grey_only','black_only','zero_cod','zero_oxygen','grey_pulses']:
  rows=copy.deepcopy(base)
  for r in rows:
   if name=='cold5':r['temperature_c']=5.
   if name=='warm30':r['temperature_c']=30.
   if name=='grey_only':r['bw_q_l_d']=0.
   if name=='black_only':r['gw_q_l_d']=0.
   if name=='zero_cod':r['bw_cod_mg_l']=r['gw_cod_mg_l']=0.
   if name=='zero_oxygen':r['first_oxygen_g_d']=0.
   if name=='grey_pulses':r['gw_q_l_d']=0. if r['day']%7 else 1400.
  for r in rows:
   for i in range(1,4):r[f'tank{i}_temperature_c']=r['temperature_c']
  rows=prepare_rows(rows);s=Session(d,rows,start_worker=False)
  while s.completed<len(rows):
   if not s._step():raise RuntimeError(s.error)
  assert all(abs(v['pretreatment_n_residual'])<1e-8 and abs(v['pretreatment_cod_residual'])<1e-8 for v in s.history)
  assert all(v['tank_nitr_2']==v['tank_nitr_3']==0 for v in s.history)
  old=copy.deepcopy(d)
  old['septic']['exchange_scheme']='legacy_pulse_validation_only'
  for i in range(1,4):
   next(n for n in old['nodes'] if n['id']==f'exchange{i}')['outputs'][f'exchange_{i}']['expr']=f'1-exp(-'+('black_q' if i<3 else 'septic_q3')+f'/septic_v{i})'
  before=Session(old,rows,start_worker=False)
  while before.completed<len(rows):
   if not before._step():raise RuntimeError(before.error)
  (out/(name+'_legacy_baseline.json.gz')).write_bytes(gzip.compress(json.dumps(before.export_case(),ensure_ascii=False,allow_nan=False).encode('utf-8'),mtime=0))
  comparisons.append(dict(scenario=name,old_pool_tn=before.history[-1]['tank_tn_3'],old_out_tn=before.history[-1]['third_effluent_tn'],new_pool_tn=s.history[-1]['tank_tn_3'],new_out_tn=s.history[-1]['third_effluent_tn'],new_field_tn=s.history[-1]['field_tn'],old_crop=before.state['st_cum_crop'],new_crop=s.state['st_cum_crop'],old_harvest=before.state['st_cum_harvest'],new_harvest=s.state['st_cum_harvest'],old_leach=before.state['st_cum_leach'],new_leach=s.state['st_cum_leach']))
  assert max(abs(v['tank_tn_3']-v['third_effluent_tn']) for v in s.history)<1e-8
  case=s.export_case();case['dataset_name']='SYNTHETIC ONLY: '+name
  (out/(name+'.json.gz')).write_bytes(gzip.compress(json.dumps(case,ensure_ascii=False,allow_nan=False).encode('utf-8'),mtime=0))
  fields=['day','feed_n','bw_org','bw_nh','bw_no','gw_org','gw_nh','gw_no','septic_q3','tank_tn_1','tank_tn_2','tank_tn_3','third_effluent_tn','field_tn','field_water_l_d','field_n_g_d','effluent_tn','pretreatment_gas','crop_uptake','harvest_export_n','leach_day','gas_day','pretreatment_n_residual','pretreatment_cod_residual','engine_n_residual','engine_water_residual']
  with (out/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
   writer=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');writer.writeheader();writer.writerows({k:r[k] for k in fields} for r in s.history)
  summaries.append(dict(scenario=name,days=s.completed,input_n=s.state['st_cum_input'],pretreatment_gas=sum(r['pretreatment_gas'] for r in s.history),crop_uptake=s.state['st_cum_crop'],harvest=s.state['st_cum_harvest'],gas=s.state['st_cum_gas'],leach=s.state['st_cum_leach'],tank_tn_end=[s.history[-1][f'tank_tn_{i}'] for i in range(1,4)],max_n_residual=max(abs(r['engine_n_residual']) for r in s.history),max_cod_residual=max(abs(r['pretreatment_cod_residual']) for r in s.history),passed=True))
 p=FeedbackPlume(Config(nx=8,nz=8,feedback_mode=1),d)
 for row in prepare_rows(base):p.advance(row,40.)
 assert len(p.history)==365 and max(abs(v['system_residual']) for v in p.history)<1e-6
 feedback=dict(days=365,whole_n_max=max(abs(v['system_residual']) for v in p.history),water_max=max(abs(v['system_water_residual']) for v in p.history),snapshot=p.snapshot())
 (out/'richards_feedback.json').write_text(json.dumps(feedback,ensure_ascii=False,allow_nan=False),encoding='utf-8',newline='\n')
 result=dict(scope='Synthetic software/physical-ledger validation, not field calibration or continuous reactor validation',settings=settings,cases=summaries,concentration_comparisons=comparisons,exchange_scheme=d['septic']['exchange_scheme'],feedback={k:v for k,v in feedback.items() if k!='snapshot'},source_sha256={str(f.relative_to(ROOT)).replace('\\','/'):hashlib.sha256(f.read_bytes()).hexdigest() for f in (ROOT/'backend').glob('*.py')})
 (out/'summary.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8',newline='\n')
 print(json.dumps(dict(directory=str(out),cases=summaries,comparisons=comparisons,feedback=result['feedback']),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
