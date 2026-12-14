"""逐省参考气候×质地×植物×负荷×水质，真实执行现有25函数过程内核。"""
from __future__ import annotations
import argparse,copy,csv,itertools,json,math,os,sys,time,traceback,shutil,hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]))
from backend.default_model import default_definition
from backend.engine import Session
from reference_data import SITES,SOILS,PLANTS,WASTEWATER

N_STATES=['st_sludge','st_soil_org','st_soil_nh','st_soil_no']+[f'st_tank{i}_{kind}' for i in (1,2,3) for kind in ('org','nh')]
SAFE_MATH=dict(exp=math.exp,log=math.log,sqrt=math.sqrt,sin=math.sin,cos=math.cos,min=min,max=max,abs=abs,clamp=lambda x,a,b:max(a,min(b,x)))

def cases():
 for site,soil,plant,load,quality in itertools.product(SITES,SOILS,PLANTS,(10,20,40),(20,30,40)):
  yield dict(case_id=f'{site["code"]}-{soil["key"]}-{plant["key"]}-L{load}-TN{quality}',site=site,soil=soil,plant=plant,load=load,tn=quality)

def inputs(case):
 site,soil,plant=case['site'],case['soil'],case['plant']
 with (Path(case.get('climate_dir',ROOT/'data/climate'))/f'{site["code"]}_2023.csv').open(encoding='utf-8-sig') as file:climate=list(csv.DictReader(file))
 ref=WASTEWATER[site['wastewater_region']];q=ref['q_design']*4
 rows=[]
 for row in climate:
  rows.append(dict(day=int(row['day']),q_l_d=q,tn_mg_l=case['tn'],cod_mg_l=sum(ref['cod_range'])/2,
                   temperature_c=float(row['temperature_c']),rain_mm=float(row['rain_mm']),pet_mm=float(row['pet_mm']),solar_mj_m2_d=float(row['solar_mj_m2_d']),extra_water_l_d=case['load']*40-q))
 for row in rows:row.update(case.get('forcing_overrides',{}))
 definition=default_definition();p=definition['parameters']
 for source,target in [('theta_r','p_theta_r'),('theta_s','p_theta_s'),('theta_fc','p_theta_fc'),('theta_wp','p_theta_wp'),('vg_n','p_vg_n'),('ks_mm_d','p_ks')]:p[target]['value']=soil[source]
 p['p_black_q_share']['value']=.2;p['p_black_n_share']['value']=.85;p['p_black_cod_share']['value']=.7
 p['p_root_max']['value']=sum(plant['root_range_m'])/2
 degree={'lettuce':650,'spinach':550,'cabbage':1100,'tomato':1600,'turf_grass':1200,'conifer':1600}[plant['key']]
 p['p_gdd_maturity']['value']=degree
 # 种植期是数值场景规则，不是省级实测农时。
 sow=next((i+1 for i in range(59,len(rows)-4) if min(r['temperature_c'] for r in rows[i:i+5])>=8),120)
 p['p_sowing_day']['value']=sow
 if plant['group']=='green_vegetation':
  p['p_sowing_day']['value']=1
  for node in definition['nodes']:
   if node['id']=='phenology':
    node['outputs']['growth_phase']['expr']='clamp(gdd_new/p_gdd_maturity,0,0.5)'
    node['outputs']['season_activity']['expr']='1 if day>=p_sowing_day and temperature_c>p_tbase else 0'
 definition['states']['st_soil_water']['value']=soil['theta_fc']*1000
 if 'soil_background' in case:
  profile=case['soil_background']
  definition['states']['st_soil_org']['value']=case['soil_stock_g_m2']*p['p_area']['value']*case['labile_fraction']
 for key,value in case.get('parameter_overrides',{}).items():p[key]['value']=value
 return definition,rows

def arithmetic_check(session):
 """独立Python算术解释路径；只验证表达式求值实现，不是现场参照。"""
 last=session.history[-1]
 context={**session.forcing[session.completed-1],**SAFE_MATH,**last,'pi':math.pi,'initial_n':session.initial_n}
 # 日末values含当日旧状态输入和所有中间量。
 maximum=0.
 for node in session.model.nodes.values():
  for variable,meta in node['outputs'].items():
   reference=float(eval(compile(meta['expr'],'<trusted-default-formula>','eval'),{'__builtins__':{}},context))
   value=last[variable]
   maximum=max(maximum,abs(reference-value)/max(1.,abs(reference)))
 return maximum

def run_one(case):
 start=time.perf_counter();definition={};rows=[]
 try:
  definition,rows=inputs(case)
  session=Session(definition,rows,start_worker=False)
  if not session.model.graph()['connection_check']['ready']:raise RuntimeError('参数/驱动有未接线项')
  initial=sum(definition['states'][key]['value'] for key in N_STATES)
  old_stock=initial;old_water=definition['states']['st_soil_water']['value'];max_n=max_water=max_arithmetic=0.;max_n_scaled=max_water_scaled=0.
  counts={node:0 for node in session.model.order}
  while session.completed<len(rows):
   node=session.model.order[session.node_index]
   if not session._step():raise RuntimeError(session.error)
   counts[node]+=1
   if session.node_index==0:
    values=session.history[-1];raw=rows[session.completed-1]
    stock=sum(values[definition['commits'][key]] for key in N_STATES)
    raw_n=raw['q_l_d']*raw['tn_mg_l']/1000
    nitrogen=math.fsum((old_stock,raw_n,-stock,-values['crop_uptake'],-values['gas_day'],-values['leach_day']))
    water=old_water+(raw['q_l_d']+raw['extra_water_l_d'])/definition['parameters']['p_area']['value']+raw['rain_mm']-values['actual_evap']-values['actual_trans']-values['bottom_drain']-values['water_new']
    max_n_scaled=max(max_n_scaled,abs(nitrogen)/(1e-6+64*math.ulp(max(1.,old_stock,raw_n,stock))))
    max_water_scaled=max(max_water_scaled,abs(water)/(1e-7+64*math.ulp(max(1.,old_water,(raw['q_l_d']+raw['extra_water_l_d'])/definition['parameters']['p_area']['value']))))
    max_n=max(max_n,abs(nitrogen));max_water=max(max_water,abs(water));old_stock=stock;old_water=values['water_new']
    if session.completed in (1,len(rows)):max_arithmetic=max(max_arithmetic,arithmetic_check(session))
  if max_n_scaled>1 or max_water_scaled>1 or max_arithmetic>1e-12:raise RuntimeError('独立数值检查超限')
  if any(value!=len(rows) for value in counts.values()):raise RuntimeError('部分函数没有逐日实际执行')
  last=session.history[-1]
  return dict(case_id=case['case_id'],region=case['site']['code'],soil=case['soil']['key'],plant=case['plant']['key'],load=case['load'],tn=case['tn'],days=session.completed,
              input_n=last['cum_input'],initial_n=initial,crop_n=last['cum_crop'],gas_n=last['cum_gas'],leach_n=last['cum_leach'],stock_n=last['stock_new'],
              max_daily_n_residual=max_n,max_daily_water_residual=max_water,max_arithmetic_relative_error=max_arithmetic,
              max_n_tolerance_fraction=max_n_scaled,max_water_tolerance_fraction=max_water_scaled,
              functions_executed=len(counts),total_function_calls=sum(counts.values()),subzero_days=sum(r['temperature_c']<0 for r in rows),
              empirical_validation=False,data_grade='gridded_climate_plus_literature_reference_and_declared_assumptions',passed=True,seconds=time.perf_counter()-start)
 except Exception as exc:
  folder=ROOT/'results/failures';folder.mkdir(parents=True,exist_ok=True)
  (folder/(case['case_id']+'.json')).write_text(json.dumps(dict(case=case,definition=definition,forcing=rows,error=str(exc),traceback=traceback.format_exc()),ensure_ascii=False,indent=2),encoding='utf-8')
  return dict(case_id=case['case_id'],region=case['site']['code'],passed=False,error=str(exc),seconds=time.perf_counter()-start)

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--workers',type=int,default=4);ap.add_argument('--limit',type=int);ap.add_argument('--name',default='national_reference');ap.add_argument('--soil-background',action='store_true');args=ap.parse_args()
 items=list(cases());items=items[:args.limit] if args.limit else items
 folder=ROOT/'results'/args.name;folder.mkdir(parents=True,exist_ok=True)
 if (folder/'cases.jsonl').exists():raise SystemExit('目标运行已有结果，请使用新的--name，禁止覆盖审计轨迹')
 climate_dir=folder/'inputs/climate';climate_dir.mkdir(parents=True,exist_ok=True)
 for file in (ROOT/'data/climate').glob('*.csv'):shutil.copy2(file,climate_dir/file.name)
 if args.soil_background:
  profiles={r['code']:r for r in json.loads((ROOT/'data/soil_profiles.json').read_text(encoding='utf-8'))}
  items=[dict(item,case_id=item['case_id']+f'-F{fraction}',soil_background=profiles[item['site']['code']]['topsoil_0_30cm'],soil_stock_g_m2=profiles[item['site']['code']]['total_n_stock_g_m2_0_30cm'],soil_coverage_quality=profiles[item['site']['code']]['spatial_coverage_quality'],labile_fraction=fraction) for item in items for fraction in (.005,.01,.02) if profiles[item['site']['code']]['status']=='complete_gridded_profile']
  shutil.copy2(ROOT/'data/soil_profiles.json',folder/'inputs/soil_profiles.json')
 for item in items:item['climate_dir']=str(climate_dir.resolve())
 (folder/'inputs/cases.json').write_text(json.dumps(items,ensure_ascii=False,indent=2),encoding='utf-8')
 source=folder/'inputs/source';source.mkdir(exist_ok=True)
 for p in (ROOT.parents[1]/'backend').glob('*.py'):shutil.copy2(p,source/p.name)
 shutil.copy2(__file__,source/'run_campaign.py')
 (folder/'environment.json').write_text(json.dumps(dict(python=sys.version,command=sys.argv,tolerances='N 1e-6 g +64 ULP; water 1e-7 mm +64 ULP; independent arithmetic relative 1e-12',started_at=__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()),indent=2),encoding='utf-8')
 hashes={str(p.relative_to(folder)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (folder/'inputs').rglob('*') if p.is_file()}
 (folder/'manifest.json').write_text(json.dumps(dict(input_sha256=hashes,code_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),ROOT.parents[1]/'backend/default_model.py',ROOT.parents[1]/'backend/engine.py']}),indent=2),encoding='utf-8')
 completed=[];start=time.perf_counter()
 with (folder/'cases.jsonl').open('w',encoding='utf-8') as out, ProcessPoolExecutor(max_workers=min(args.workers,6)) as pool:
  jobs={pool.submit(run_one,item):item for item in items}
  for future in as_completed(jobs):
   try:row=future.result()
   except Exception as exc:
    item=jobs[future];row=dict(case_id=item['case_id'],region=item['site']['code'],passed=False,error='worker_failure: '+str(exc))
   completed.append(row);out.write(json.dumps(row,ensure_ascii=False)+'\n');out.flush()
   status=dict(total=len(items),completed=len(completed),passed=sum(r['passed'] for r in completed),failed=sum(not r['passed'] for r in completed),elapsed_seconds=time.perf_counter()-start,scope='implementation_and_numerical_scenario_validation_not_field_calibration')
   (folder/'status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf-8')
   if len(completed)%100==0 or len(completed)==len(items):print(json.dumps(status,ensure_ascii=False),flush=True)
 summary={**status,'regions':len({r['region'] for r in completed}),'function_calls':sum(r.get('total_function_calls',0) for r in completed),
          'max_n_error':max((r.get('max_daily_n_residual',0) for r in completed),default=0),'max_water_error':max((r.get('max_daily_water_residual',0) for r in completed),default=0),
          'data_warning':'黑灰水分流、植物生理和土壤水力为文献参考/明示假设；真实气候为34个点的网格资料，非省均值。寒区冻结过程未建模。',
          'ground_truth_type':'simulation_only_and_independent_arithmetic_checks','all_passed':all(r['passed'] for r in completed)}
 (folder/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
 return int(not summary['all_passed'])

if __name__=='__main__':raise SystemExit(main())
