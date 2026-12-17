"""Reproducible synthetic-only allocation and independent-control-volume checks.

Run from the repository: python validation/validate_management.py
No measured data, case archives or manuscript inputs are read.
"""
import copy, gzip, hashlib, json, math, sys, time
from dataclasses import asdict
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.default_model import default_definition, demo_forcing
from backend.plant_management import build_definition, example_plan
from backend.management import configure
from backend.engine import Session
from backend.spatial import Config, Plume
from backend.comparison import compare


def analytic():
    """No-flow complete-root first-order nitrate decay has a known solution."""
    answers=[]
    for rate in (.01, -math.log(1-.23)):
        p=Plume(Config(flow_mode='prescribed',nx=8,nz=8,depth=1.,root_depth=1.,pipe_depth=.3,diffusivity=0,dispersivity=0,hydrolysis='0',nitrification='0',denitrification='0',uptake=str(rate)))
        for day in range(1,31):
            p.advance(dict(day=day,soil_org_in=0.,soil_nh_in=0.,soil_no_in=1. if day==1 else 0.,bottom_drain=0.,temperature_c=20.,season_activity=1.),40.)
        expected=.1*math.exp(-rate*30)
        error=abs(float(p.mass.sum())-expected)
        assert error<1e-12 and abs(p.snapshot()['balance']['residual'])<1e-12
        answers.append(dict(rate_per_day=rate,days=30,initial_g_N=.1,stock_expected=expected,stock_computed=float(p.mass.sum()),error=error))
    return answers


def main():
    started=time.monotonic();out=ROOT/'validation/management';out.mkdir(exist_ok=True)
    checks=analytic();records=[];summaries=[]
    forcing=demo_forcing(365)
    # An explicit artificial annual cycle, independent of all field datasets.
    for i,row in enumerate(forcing):
        row.update(tn_mg_l=60.,nh4_mg_l=20.,no3_mg_l=10.,q_l_d=400.,extra_water_l_d=0.,temperature_c=18+12*math.sin(2*math.pi*(i-80)/365),rain_mm=12. if i%9==0 else 0.,pet_mm=3.5,solar_mj_m2_d=16.)
    inputs=dict(scope='Synthetic only; not a field reconstruction',forcing=forcing,calendar=example_plan(),settings=[]) 
    for mode in (0,1,2):
        settings=dict(speciation=1,mode=mode,max_load=5.,target_theta=.30,active_only=1,root_water=1)
        d=configure(build_definition(default_definition(),example_plan()),settings)
        s=Session(d,forcing,start_worker=False)
        while s.completed<365:assert s._step(),s.error
        assert s.model.graph()['connection_check']['ready']
        variants=[('default_2d',Config(nx=8,nz=12))]
        # A depth-only paired intervention attributes a structural difference;
        # it is not a calibration and does not make either model field-valid.
        if mode==0:variants.append(('matched_depth',Config(nx=8,nz=12,depth=1.)))
        for label,config in variants:
            p=Plume(config)
            for r in s.history:p.advance(r,40.)
            pair=compare(d,s.history,p.snapshot())
            assert pair['aligned'] and pair['day']==365
            for metric in pair['metrics']:
                if metric['key'] in ('applied_n','applied_nitrate','infiltration'):assert abs(metric['difference'])<1e-8
            assert abs(p.snapshot()['balance']['residual'])<1e-8
            max_n=max(abs(r['engine_n_residual']) for r in s.history)
            max_w=max(abs(r['engine_water_residual']) for r in s.history)
            assert max_n<1e-6 and max_w<1e-7
            summary=dict(case_id=f'mode_{mode}_{label}',days=365,settings=settings,spatial_config=asdict(config),comparison=pair,max_daily_process_n_residual_g=max_n,max_daily_process_water_residual_mm=max_w,max_daily_spatial_n_residual_g=max(abs(r['residual']) for r in p.history),max_daily_spatial_water_residual_m3=max(abs(r['water_residual']) for r in p.history),cumulative_diverted_n_g=s.state['st_cum_diverted'],cumulative_diverted_water_l=s.state['st_cum_diverted_water'],passed=True)
            summaries.append(summary);records.append(dict(**summary,definition=d,forcing=forcing,process_history=s.history,spatial_history=p.history))
            print(summary['case_id'], 'PASS',flush=True)
        inputs['settings'].append(settings)
    (out/'inputs.json').write_text(json.dumps(inputs,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    (out/'results.json.gz').write_bytes(gzip.compress(json.dumps(records,ensure_ascii=False,allow_nan=False).encode(),mtime=0))
    report=dict(scope='Synthetic function/physics regression; not field validation. No adjustment of solver parameter bounds or conservation thresholds.',analytical_checks=checks,cases=summaries,elapsed_seconds=time.monotonic()-started)
    (out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file() and p.name!='sha256.json'}
    (out/'sha256.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')

if __name__=='__main__':main()
