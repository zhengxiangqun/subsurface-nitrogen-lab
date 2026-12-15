import math
import numpy as np
import pytest
from backend.spatial import Config as SpatialConfig,Plume

# Regression tests of the explicitly archived pre-0.3 prescribed-flow kernel.
def Config(**kwargs):return SpatialConfig(flow_mode="prescribed",**kwargs)

def row(**changes):
    return dict(soil_org_in=0.,soil_nh_in=0.,bottom_drain=0.,temperature_c=20.,season_activity=0.,day=1.,**changes)

def test_exact_first_order_hydrolysis_and_conservation():
    p=Plume(Config(diffusivity=0,dispersivity=0,hydrolysis='.2',nitrification='0',denitrification='0',uptake='0'))
    p.mass[0,10,20]=100
    result=p.advance(row(),40)
    assert result['organic']==pytest.approx(100*math.exp(-.2),abs=1e-12)
    assert result['ammonium']==pytest.approx(100*(1-math.exp(-.2)),abs=1e-12)
    assert result['residual']==pytest.approx(0,abs=1e-12)

def gaussian_error(n):
    p=Plume(Config(nx=n,nz=n,width=4,depth=4,diffusivity=.02))
    x=(np.arange(n)+.5)*p.dx;z=(np.arange(n)+.5)*p.dz
    radius=(x[None,:]-2)**2+(z[:,None]-2)**2
    sigma=.2;t=.25;d=.02
    initial=np.exp(-radius/(2*sigma**2))/(2*math.pi*sigma**2)
    mass=initial*p.dx*p.dz
    dt=.8/(2*d*(1/p.dx**2+1/p.dz**2));steps=math.ceil(t/dt)
    for _ in range(steps):mass,_=p.transport(mass,0,d,t/steps)
    exact=np.exp(-radius/(2*(sigma**2+2*d*t)))/(2*math.pi*(sigma**2+2*d*t))
    assert mass.min()>=0
    assert abs(mass.sum()-initial.sum()*p.dx*p.dz)<1e-12
    return float(np.abs(mass/(p.dx*p.dz)-exact).sum()*p.dx*p.dz)

def test_analytic_gaussian_diffusion_and_grid_convergence():
    errors=[gaussian_error(n) for n in (20,40,80)]
    assert errors[2]<errors[1]<errors[0]
    assert errors[2]<.004

def test_advective_centroid_and_retardation():
    p=Plume(Config(depth=4,nz=80))
    z=(np.arange(80)+.5)*p.dz;mass=np.zeros((80,40));mass[10,20]=1
    def run(v):
        m=mass.copy()
        for _ in range(100):m,_=p.transport(m,v,0,.01)
        return float((m.sum(axis=1)*z).sum())
    assert run(.2)-z[10]==pytest.approx(.2,abs=1e-10)
    assert (run(.2)-z[10])/(run(.2/3)-z[10])==pytest.approx(3,abs=1e-8)

def test_open_bottom_mass_exact_and_no_negative_cells():
    p=Plume(Config());p.mass[2,-1,5]=1
    m,leach=p.transport(p.mass[2],.1,0,.05)
    assert m.sum()+leach==pytest.approx(1,abs=1e-14)
    assert leach==pytest.approx(.05)

def test_annual_source_reaction_uptake_transport_mass_balance():
    p=Plume(Config())
    for day in range(1,366):
        p.advance(dict(soil_org_in=2,soil_nh_in=3,bottom_drain=10,temperature_c=25,season_activity=1,day=day),40)
    b=p.snapshot()['balance']
    assert b['input']==pytest.approx(182.5)
    assert abs(b['residual'])<1e-9
    assert np.all(p.mass>=0)
    assert b['leach']>0 and b['gas']>0 and b['uptake']>0

def test_invalid_formula_rolls_back_spatial_transaction():
    p=Plume(Config(hydrolysis='1/(temperature_c-20)'))
    with pytest.raises(ValueError):p.advance(row(),40)
    assert p.mass.sum()==0 and p.total_in==0 and len(p.history)==0

def test_combined_transport_reaction_source_and_uptake_refinement():
    values=[]
    for nx,nz in ((20,12),(40,24),(80,48)):
        plume=Plume(Config(nx=nx,nz=nz,diffusivity=.02,root_depth=2.4))
        for day in range(1,31):
            plume.advance(dict(day=day,soil_org_in=2,soil_nh_in=3,bottom_drain=30,temperature_c=20,season_activity=1),40)
        b=plume.snapshot()['balance'];values.append(np.array([b[k] for k in ('stock','gas','uptake','leach')]))
    coarse=np.linalg.norm(values[0]-values[1],ord=1)
    fine=np.linalg.norm(values[1]-values[2],ord=1)
    assert fine<coarse
    assert fine/max(1,np.linalg.norm(values[2],ord=1))<.08

def test_reconnecting_reaction_order_changes_real_calculation():
    normal=Plume(Config(diffusivity=0,dispersivity=0))
    rewired=Plume(Config(diffusivity=0,dispersivity=0,reaction_order='nitrification,hydrolysis,denitrification,uptake'))
    driver=dict(day=1,soil_org_in=10,soil_nh_in=0,bottom_drain=0,temperature_c=20,season_activity=0)
    a=normal.advance(driver,40);b=rewired.advance(driver,40)
    assert a['nitrification']>0 and b['nitrification']==0
    assert abs(a['residual'])<1e-12 and abs(b['residual'])<1e-12

def test_rate_pin_dependencies_change_with_actual_expression():
    p=Plume(Config(hydrolysis='.02*season_activity',nitrification='.001*day',denitrification='0'))
    dependencies=p.snapshot()['rate_dependencies']
    assert dependencies['hydrolysis']==['season_activity']
    assert dependencies['nitrification']==['day']
    assert dependencies['denitrification']==[]

@pytest.mark.parametrize('config',[Config(theta=0),Config(retardation=.5),Config(nx=0),Config(hydrolysis='unknown+1')])
def test_invalid_configuration_rejected(config):
    with pytest.raises(ValueError):Plume(config)
