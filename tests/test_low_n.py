"""Regression for the preserved vg_n=1.05 failure and stable default equations."""
from decimal import Decimal,localcontext
import numpy as np
import pytest
from backend.spatial import Config,Plume
from backend.water import Richards

def test_near_saturated_conductivity_matches_80_digit_original_equation():
    c=Config(nx=8,nz=8,vg_n=1.05);w=Richards(c)
    for head in (-1.,-1e-6,-1e-12,-1e-16,-1e6,-1e12,-1e20):
        with localcontext() as context:
            context.prec=80;n=Decimal('1.05');m=1-1/n
            se=(1+(Decimal('3.6')*-Decimal(str(head)))**n)**(-m)
            expected=float(Decimal('.2496')*se.sqrt()*(1-(1-se**(1/m))**m)**2)
        assert float(w.properties(np.array([[head]]))[1][0,0])==pytest.approx(expected,rel=1e-12,abs=1e-300)

@pytest.mark.parametrize('bottom',['closed','free_drainage'])
@pytest.mark.parametrize('nx,days,dt',[(8,30,.2),(8,30,.05),(16,30,.2),(16,30,.05)])
def test_original_low_n_wetting_front_completes_and_closes_independent_ledgers(bottom,nx,days,dt):
    p=Plume(Config(nx=nx,nz=nx,max_dt=dt,vg_n=1.05,bottom_boundary=bottom));old_water=p.water.initial;old_n=0.
    for day in range(1,days+1):
        row=dict(day=day,soil_org_in=2.,soil_nh_in=3.,soil_water_mm=10.,rain_mm=0.,soil_evap=1.,pot_trans=2.,temperature_c=20.,season_activity=1.)
        r=p.advance(row,40)
        assert abs(old_water+.04-r['water_et']-r['water_drainage']-r['water_stock'])<2e-7
        assert abs(old_n+.5-r['stock']-r['denitrification']-r['uptake']-r['leach'])<1e-8
        assert p.mass.min()>=0
        old_n=r['stock'];old_water=r['water_stock']

def test_custom_conductivity_expression_is_still_evaluated_as_written():
    w=Richards(Config(nx=8,nz=8,vg_n=1.05,conductivity='ksat*Se'))
    theta,k=w.properties(np.array([[-1e-8]]));se=(theta-w.c.theta_r)/(w.c.theta_s-w.c.theta_r)
    assert k==pytest.approx(w.c.ksat*se,abs=1e-15)


def test_wetting_front_flux_jacobian_is_monotone_and_matches_finite_differences():
    w=Richards(Config(nx=8,nz=8,vg_n=1.05,bottom_boundary='closed'))
    h=w.h.copy();h[2:5,2:5]=-1e-6
    source=np.zeros_like(h);r,j=w.residual(h,w.theta,source,.1,True)
    dense=j.toarray();assert np.all(np.isfinite(dense));off=dense.copy();np.fill_diagonal(off,0)
    assert np.max(off)<=1e-14
    assert np.min(np.diag(dense))>0
    for index in (0,18,27,63):
        eps=1e-11 if h.ravel()[index]>-1e-5 else 1e-6
        hp=h.copy();hm=h.copy();hp.ravel()[index]+=eps;hm.ravel()[index]-=eps
        expected=(w.residual(hp,w.theta,source,.1)[0]-w.residual(hm,w.theta,source,.1)[0])/(2*eps)
        assert dense[:,index]==pytest.approx(expected,rel=2e-5,abs=2e-8)


def test_low_n_inverse_retention_dry_head_is_not_artificially_clipped():
    c=Config(nx=8,nz=8,vg_n=1.05,bottom_boundary='closed');w=Richards(c)
    target=.15;m=1-1/c.vg_n;se=(target-c.theta_r)/(c.theta_s-c.theta_r)
    head=-(se**(-1/m)-1)**(1/c.vg_n)/c.alpha
    assert head < -1e6
    w.h[:]=head;w.theta=w.properties(w.h)[0]
    # Disable gravity with a hydrostatic potential; at this extreme the face
    # flows are negligible but the original local water balance still applies.
    result=w.step(np.zeros_like(w.h),.05)
    assert np.max(np.abs(result[1]-target))<1e-12
    assert np.max(np.abs(result[0]-head))<1e-6
