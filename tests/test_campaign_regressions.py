"""Failures first observed in the MiroFish-assisted full-surface campaign."""
import pytest
from backend.expressions import Expression,FormulaError
from backend.default_model import default_definition,demo_forcing
from backend.engine import Session

def test_declared_vg_n_lower_bound_runs_without_unsafe_power_rejection():
    d=default_definition();d['parameters']['p_vg_n']['value']=1.01
    s=Session(d,demo_forcing(2),start_worker=False)
    for _ in range(50):assert s._step(),s.error
    assert s.completed==2 and 0<=s.history[-1]['conductivity_mm']<=d['parameters']['p_ks']['value']

def test_large_positive_power_on_bounded_saturation_is_safe_but_growth_stays_guarded():
    assert Expression('x**1000').evaluate({'x':.5})==pytest.approx(.5**1000)
    assert Expression('x**1000').evaluate({'x':0})==0
    assert Expression('x**1000').evaluate({'x':1})==1
    for formula in ('2**1000','0.5**-1000','(-2)**1000'):
        with pytest.raises(FormulaError):Expression(formula).evaluate({})

def test_spatial_and_scalar_function_semantics_agree_at_clamp_limits_and_large_powers():
    import numpy as np
    from backend.water import field_expression
    for formula in ('clamp(x,5,2)','x**1000','clamp(x,0,1)'):
        expression=Expression(formula);values=np.array([0.,.5,1.])
        assert field_expression(expression,{'x':values})==pytest.approx([expression.evaluate({'x':float(v)}) for v in values])
    for formula in ('min(x)','max()','sqrt(1,2)','clamp(x,0)'):
        with pytest.raises(FormulaError):Expression(formula)

def test_zero_tissue_n_demand_does_not_create_artificial_nitrogen_growth_stress():
    d=default_definition();d['parameters']['p_sowing_day']['value']=1;d['parameters']['p_plant_n_frac']['value']=0
    s=Session(d,demo_forcing(1),start_worker=False)
    for _ in range(25):assert s._step(),s.error
    v=s.history[0]
    assert v['growth_potential']>0 and v['n_demand']==0 and v['n_stress']==0
    assert v['growth_actual']==pytest.approx(v['growth_potential'])
