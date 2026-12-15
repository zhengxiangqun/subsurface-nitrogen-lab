import ast
import copy
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend.notation import format_formula,register
from backend.default_model import default_definition
from backend.spatial import Config

def tex(source):return format_formula(source)['latex']

def test_fraction_power_and_parentheses_preserve_expression_structure():
    assert tex('a/(b+c)')==r'\frac{a}{b+c}'
    assert tex('(a+b)**2')==r'\left(a+b\right)^{2}'
    assert tex('-a**2')==r'-a^{2}'
    assert tex('(-a)**2')==r'\left(-a\right)^{2}'
    assert tex('a-(b-c)')==r'a-\left(b-c\right)'
    assert tex('(a**b)**c')==r'\left(a^{b}\right)^{c}'
    assert tex('a**(b**c)')==r'a^{b^{c}}'

def test_piecewise_conditions_and_boolean_indicators():
    assert tex('a if x>0 else b')==r'\begin{cases}a & x>0\\b & \text{otherwise}\end{cases}'
    assert r'\land' in tex('1 if x>0 and y<=2 else 0')
    assert tex('(x>0)*a')==r'\mathbf{1}_{\{x>0\}}\cdot a'

def test_clamp_matches_actual_max_low_min_high_value_even_inverted_bounds():
    assert tex('clamp(x,2,1)')==r'\max\left(2,\,\min\left(1,\,x\right)\right)'
    assert tex('sqrt(x)+exp(-x)+abs(y)+log(z)')==r'\sqrt{x}+e^{-x}+\left|y\right|+\ln\left(z\right)'

def test_symbol_legend_is_unambiguous_for_shared_scientific_aliases():
    formatted=format_formula('p_area+area','answer')
    symbols={v['key']:v['latex'] for v in formatted['variables']}
    assert symbols['p_area']!=symbols['area']
    assert all(value in formatted['latex'] for value in symbols.values())

def test_all_default_calculation_and_overview_equations_and_spatial_functions():
    definition=default_definition();before=copy.deepcopy(definition);count=0
    for node in definition['nodes']:
        for key,output in node['outputs'].items():
            result=format_formula(output['expr'],key);assert result['latex'] and result['source']==output['expr'];count+=1
    for model in definition['models']:
        for source in model['equations']:assert format_formula(source,mode='summary')['latex']
    for key in ('retention','conductivity','water_stress','pipe_water_expr','rain_expr','evaporation_expr','transpiration_expr','hydrolysis','nitrification','denitrification','uptake'):
        assert format_formula(getattr(Config(),key),key)['latex']
    assert count==134 and definition==before

def test_formatter_never_evaluates_or_runs_unknown_code():
    assert r'\frac{1}{0}'==tex('1/0')
    with pytest.raises(ValueError):tex('__import__("os")')
    with pytest.raises(ValueError):tex('x.__class__')
    with pytest.raises(ValueError):format_formula('x',r'\htmlClass{bad}')

def test_batch_errors_are_local_and_do_not_prevent_valid_results():
    app=FastAPI();register(app);client=TestClient(app)
    result=client.post('/api/notation',json={'items':[{'source':'a/b','lhs':'c'},{'source':'a+'},{'source':'sqrt(x)'}]}).json()['items']
    assert result[0]['latex']==r'c=\frac{a}{b}'
    assert result[1]['error'] and result[2]['latex']==r'\sqrt{x}'
