"""Reproducible v0.3 numerical checks; measured climate, declared scenarios.

Run from repository root. Native HYDRUS benchmark is optional and clearly skipped
when not installed; the province simulations are not field validation.
"""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,json,sys,time,gzip,platform
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent/'campaign'))
from backend.spatial import Config,Plume
from backend.engine import Session
from backend.water import Richards
from backend.native_water import run_column,status
from reference_data import SITES,SOILS,PLANTS
from run_campaign import inputs

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--days',type=int,default=30);parser.add_argument('--sites',type=int,default=34)
    parser.add_argument('--output-dir',type=Path)
    args=parser.parse_args();repo=Path(__file__).resolve().parents[1]
    out=args.output_dir or Path(__file__).resolve().parent/'coupling_runs'/datetime.now().strftime('%Y%m%d-%H%M%S')
    if out.exists():raise SystemExit('Use a fresh output directory to preserve previous simulation records')
    out.mkdir(parents=True)
    source_files=list((repo/'backend').glob('*.py'))+[Path(__file__).resolve(),Path(__file__).resolve().parent/'campaign/run_campaign.py',Path(__file__).resolve().parent/'campaign/reference_data.py']
    source_hashes={str(p.relative_to(repo)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files}
    (out/'start.json').write_text(json.dumps(dict(started=datetime.now().astimezone().isoformat(),python=platform.python_version(),source_sha256=source_hashes,days=args.days,sites=args.sites),indent=2),encoding='utf-8')
    (out/'cases').mkdir()
    started=time.time();records=[]
    for index,site in enumerate(SITES[:args.sites]):
        soil=SOILS[index%len(SOILS)];plant=PLANTS[index%len(PLANTS)]
        case=dict(site=site,soil=soil,plant=plant,load=(10,20,40)[index%3],tn=30)
        definition,rows=inputs(case);rows=rows[:args.days]
        session=Session(definition,rows,start_worker=False)
        c=Config(nx=8,nz=12,max_dt=.2,theta_r=soil['theta_r'],theta_s=soil['theta_s'],vg_n=soil['vg_n'],ksat=soil['ks_mm_d']/1000,
                 wilting_theta=soil['theta_wp'],field_capacity=soil['theta_fc'],root_depth=min(2.4,sum(plant['root_range_m'])/2))
        # alpha is the declared default, not a SoilGrids measurement.
        p=Plume(c);error=None
        try:
            for raw in rows:
                session.control('step_day')
                if session.error:raise ValueError(session.error)
                p.advance({**raw,**session.history[-1]},40)
        except Exception as exc:error=str(exc)
        s=p.snapshot();record=dict(region=site['code'],soil=soil['key'],plant=plant['key'],load=case['load'],days=len(p.history),requested_days=len(rows),
                 max_daily_water_residual=max([abs(r['water_residual']) for r in p.history] or [0]),max_daily_n_residual=max([abs(r['residual']) for r in p.history] or [0]),
                 minimum_cell_n=float(p.mass.min()),water=s['water']['balance'],nitrogen=s['balance'],error=error,passed=error is None and len(p.history)==len(rows))
        records.append(record)
        with gzip.open(out/'cases'/(site['code']+'.json.gz'),'wt',encoding='utf-8') as file:
            json.dump(dict(result=record,definition=definition,forcing=rows,process_history=session.history,spatial_history=p.history,final_spatial=s),file,allow_nan=False)
        print(site['code'],len(p.history),'passed' if record['passed'] else error,flush=True)
    native=dict(status(),skipped=True)
    if status()['available']:
        forcing=[{'infiltration_mm':10.}]*5
        native=run_column({'rows':forcing});native['skipped']=False
        comparison=[]
        for nz in (20,40,80):
            p=Plume(Config(nx=8,nz=nz,max_dt=.025,pipe_water_expr='0',rain_expr='rain_mm',evaporation_expr='0',transpiration_expr='0'))
            for day in range(1,6):p.advance(dict(day=day,soil_org_in=0,soil_nh_in=0,rain_mm=10,temperature_c=20,season_activity=0),40)
            storage=p.water.theta.sum()*p.dx*p.dz/p.config.width
            # Extrapolate the cell-centre head to the imposed-flux surface.
            k=p.water.properties(p.water.h)[1][0].mean()
            head=p.water.h[0].mean()+(.01/k-1)*p.dz/2
            native_profile=native['final_profile']
            z=(np.arange(nz)+.5)*p.dz
            native_h=np.interp(z,[r['depth_m'] for r in native_profile],[r['head_m'] for r in native_profile])
            native_theta=np.interp(z,[r['depth_m'] for r in native_profile],[r['water_content'] for r in native_profile])
            head_l2=float(np.sqrt(np.mean((p.water.h.mean(axis=1)-native_h)**2)))
            theta_l2=float(np.sqrt(np.mean((p.water.theta.mean(axis=1)-native_theta)**2)))
            comparison.append(dict(nz=nz,head_profile_l2_m=head_l2,water_content_profile_l2=theta_l2,storage_m=float(storage),native_storage_m=native['rows'][-1]['storage_m'],storage_abs_error_m=abs(float(storage)-native['rows'][-1]['storage_m']),
                                   surface_head_m=float(head),native_surface_head_m=native['rows'][-1]['head_top_m'],surface_head_abs_error_m=abs(float(head)-native['rows'][-1]['head_top_m']),
                                   bottom_m=p.water.drain/p.config.width,native_bottom_m=native['rows'][-1]['cumulative_bottom_m']))
        native['comparison']=comparison
        native['legacy_surface_point_error_monotone']=all(a['surface_head_abs_error_m']>b['surface_head_abs_error_m'] for a,b in zip(comparison,comparison[1:]))
        native['convergence_criterion']='Whole-profile head and moisture RMS errors must decrease on every grid refinement; finest head RMS <0.01 m; original finest surface-head <0.01 m and all storage/drainage <2e-4 m retained. The previous single extrapolated point error is also reported, but is not a norm of the field.' 
        native['comparison_scope']='Matching 1-D surface infiltration, no ET/N, default VG parameters. Cell-centre FV versus native nodal FE; not a 2-D native validation or field calibration.'
    report=dict(version='0.3.0',scope='One declared hydraulic/plant scenario per reference climate point; not full-factorial national validation. Daily gridded climate sources in validation/campaign/data/source_registry.json. Soil hydraulic/plant settings are declared references; alpha is a default assumption. No freezing/thawing physics.',
                days=args.days,scenarios=records,native=native,seconds=time.time()-started,
                source_sha256=source_hashes)
    report['sources_unchanged_during_run']=all(hashlib.sha256((repo/name).read_bytes()).hexdigest()==digest for name,digest in source_hashes.items())
    comparisons=native.get('comparison',[])
    native_check=native.get('skipped') or (all(r['storage_abs_error_m']<2e-4 and abs(r['bottom_m']-r['native_bottom_m'])<2e-4 for r in comparisons)
                    and comparisons[-1]['surface_head_abs_error_m']<.01 and comparisons[-1]['head_profile_l2_m']<.01
                    and all(a['head_profile_l2_m']>b['head_profile_l2_m'] and a['water_content_profile_l2']>b['water_content_profile_l2'] for a,b in zip(comparisons,comparisons[1:])))
    report['passed']=all(r['passed'] for r in records) and native_check and report['sources_unchanged_during_run']
    (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('passed:',report['passed'],'seconds:',report['seconds'],flush=True)
    if not report['passed']:raise SystemExit(1)

if __name__=='__main__':main()
