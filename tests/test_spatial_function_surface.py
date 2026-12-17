import math
from dataclasses import asdict
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend.engine import Session
from backend.spatial import Config
from backend.spatial_api import register

PINS=dict(h=-1.,Se=.5,theta_r=.078,theta_s=.43,alpha=3.6,n=1.56,ksat=.2496,water_content=.3,water_saturation=.6,wilting_theta=.12,field_capacity=.3,temperature_c=20.,season_activity=1.,day=1,soil_water_mm=10.,rain_mm=2.,soil_evap=1.,pot_trans=2.,pet_mm=3.,q_l_d=400.,extra_water_l_d=0.,p_area=40.)
EXPECTED=dict(retention=.078+(.43-.078)/(1+3.6**1.56)**(1-1/1.56),conductivity=.2496*math.sqrt(.5)*(1-(1-.5**(1/(1-1/1.56)))**(1-1/1.56))**2,water_stress=1.,hydrolysis=.02,nitrification=.04,denitrification=.006,uptake=.01,pipe_water_expr=10.,rain_expr=2.,evaporation_expr=1.,transpiration_expr=2.)

@pytest.mark.parametrize('name',list(EXPECTED))
def test_every_editable_spatial_function_has_pointwise_isolation_with_explicit_pins(name):
    app=FastAPI();session=Session(start_worker=False);register(app,session);before=session.snapshot()
    result=TestClient(app).post('/api/spatial/function',json=dict(function=name,config=asdict(Config(nx=8,nz=8)),values=PINS))
    assert result.status_code==200,result.text
    assert result.json()['function']==name and result.json()['result']==pytest.approx(EXPECTED[name])
    assert session.snapshot()==before
