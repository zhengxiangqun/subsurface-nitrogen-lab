"""Run all 350 official city coefficients against province reference climates."""
import copy,json,time,shutil,hashlib,sys
from concurrent.futures import ProcessPoolExecutor,as_completed
from run_campaign import ROOT,run_one
from reference_data import SITES,SOILS,PLANTS

def main():
 name=sys.argv[1] if len(sys.argv)>1 else 'official_350';folder=ROOT/'results'/name
 if folder.exists():raise SystemExit('Refuse to overwrite existing run')
 folder.mkdir();input_dir=folder/'inputs';input_dir.mkdir()
 shutil.copytree(ROOT/'data/climate',input_dir/'climate')
 shutil.copy2(ROOT/'data/official_rural_coefficients.json',input_dir/'official_rural_coefficients.json')
 profiles={r['code']:r for r in json.loads((ROOT/'data/soil_profiles.json').read_text(encoding='utf-8'))}
 sites={s['name_zh']:s for s in SITES};records=json.loads((input_dir/'official_rural_coefficients.json').read_text(encoding='utf-8'))['records']
 items=[]
 for row in records:
  site=sites[row['province']];profile=profiles[site['code']]
  for soil in SOILS:
   for plant in PLANTS:
    q=row['q_l_person_d']*4
    item=dict(case_id=f'official-{row["code"]}-{soil["key"]}-{plant["key"]}',site=site,soil=soil,plant=plant,load=20,tn=row['derived_tn_mg_l'],climate_dir=str((input_dir/'climate').resolve()),
              forcing_overrides=dict(q_l_d=q,tn_mg_l=row['derived_tn_mg_l'],cod_mg_l=row['derived_cod_mg_l'],extra_water_l_d=800-q),soil_background=profile['topsoil_0_30cm'],soil_stock_g_m2=profile['total_n_stock_g_m2_0_30cm'],soil_coverage_quality=profile['spatial_coverage_quality'],labile_fraction=.01,official_coefficient=row)
    items.append(item)
 (input_dir/'cases.json').write_text(json.dumps(items,ensure_ascii=False,indent=2),encoding='utf-8')
 source=input_dir/'source';source.mkdir()
 for p in (ROOT.parents[1]/'backend').glob('*.py'):shutil.copy2(p,source/p.name)
 for p in (ROOT/'run_campaign.py',ROOT/'run_official.py'):shutil.copy2(p,source/p.name)
 (folder/'manifest.json').write_text(json.dumps({str(p.relative_to(folder)):hashlib.sha256(p.read_bytes()).hexdigest() for p in input_dir.rglob('*') if p.is_file()},indent=2),encoding='utf-8')
 complete=[];start=time.perf_counter()
 with (folder/'cases.jsonl').open('w',encoding='utf-8') as out,ProcessPoolExecutor(max_workers=2) as pool:
  jobs={pool.submit(run_one,item):item for item in items}
  for future in as_completed(jobs):
   try:row=future.result()
   except Exception as exc:row=dict(case_id=jobs[future]['case_id'],passed=False,error=str(exc))
   complete.append(row);out.write(json.dumps(row,ensure_ascii=False)+'\n');out.flush()
   status=dict(total=len(items),completed=len(complete),passed=sum(r['passed'] for r in complete),failed=sum(not r['passed'] for r in complete),elapsed_seconds=time.perf_counter()-start)
   (folder/'status.json').write_text(json.dumps(status,indent=2),encoding='utf-8')
   if len(complete)%500==0:print(status,flush=True)
 summary={**status,'cities':350,'provinces':31,'function_calls':sum(r.get('total_function_calls',0) for r in complete),'empirical_validation':False,'scope':'Official mixed-rural coefficients; city coefficients crossed with the selected PROVINCE reference climate/soil, not measured city climate or separated black/grey quality','all_passed':all(r['passed'] for r in complete)}
 (folder/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8');print(summary)
 return int(not summary['all_passed'])
if __name__=='__main__':raise SystemExit(main())
