"""Known-input scalar references for every process, not field calibration."""
import math
import pytest
from backend.default_model import default_definition
from backend.engine import CompiledModel

def calculate(node,changes):
    model=CompiledModel(default_definition())
    values={key:1. for key in model.variables}
    values.update({k:v['value'] for k,v in model.definition['parameters'].items()})
    values.update({k:v['value'] for k,v in model.definition['states'].items()})
    values['pi']=math.pi
    values.update(changes)
    for key in model.output_order[node]:values[key]=model.expressions[key].evaluate(values)
    return values

REFERENCES=[
 ('source',dict(q_l_d=400,tn_mg_l=60,temperature_c=20,p_black_n_share=.8),dict(feed_n=24,black_n=19.2,grey_n=4.8,t_factor=1)),
 ('effluent',dict(out_org_3=2,out_nh_3=3,grey_org=4,grey_nh=5,q_l_d=400,extra_water_l_d=400,p_area=40),dict(soil_org_in=6,soil_nh_in=8,soil_water_mm=20,effluent_tn=17.5)),
 ('water_boundary',dict(st_soil_water=200,soil_water_mm=10,rain_mm=5,st_root_depth=.5,p_soil_depth=1,pet_mm=4,st_canopy=.5,p_evap_fraction=.5),dict(water_available=215,root_factor=.5,pot_trans=2,soil_evap=1)),
 ('conductivity',dict(water_available=400,p_soil_depth=1,p_theta_r=.1,p_theta_s=.4,p_vg_n=2,p_ks=100),dict(theta_before=.4,se=1,vg_m=.5,conductivity_mm=100)),
 ('water_balance',dict(water_available=500,p_theta_s=.4,p_theta_fc=.3,p_theta_wp=.1,p_soil_depth=1,soil_evap=2,pot_trans=4,root_factor=.5,conductivity_mm=10),dict(actual_evap=2,actual_trans=2,bottom_drain=106,water_new=390,wfps=.975,water_stress=.5)),
 ('soil_receive',dict(st_soil_org=10,soil_org_in=3,st_soil_nh=5,soil_nh_in=2,st_soil_no=7,st_soil_cod=20,soil_cod_in=4),dict(org_pool=13,nh_pool=7,no_pool=7,cod_pool=24)),
 ('mineralization',dict(org_pool=100,nh_pool=5,cod_pool=100,t_factor=1,wfps=.6,p_opt_wfps=.6,p_mineral_rate=.1,p_resp_rate=.1),dict(moisture_activity=1,mineralization=100*(1-math.exp(-.1)),org_after=100*math.exp(-.1),cod_after=100*math.exp(-.1))),
 ('nitrification',dict(nh_after=100,no_pool=0,t_factor=1,wfps=.6,p_oxygen_ref=.6,p_nitr_rate=.1,p_nitr_n2o_frac=.02),dict(oxygen_activity=1,nitrification=100*(1-math.exp(-.1)),nitr_n2o=2*(1-math.exp(-.1)),nh_nitr=100*math.exp(-.1),no_nitr=98*(1-math.exp(-.1)))),
 ('denitrification',dict(no_nitr=100,wfps=1,p_denit_threshold=.6,cod_after=100,p_cod_half=100,p_denit_rate=1,t_factor=1,p_cod_per_n=10,p_denit_n2o_frac=.2),dict(anoxia=1,carbon_limit=.5,denitrification=10,denit_n2o=2,denit_n2=8,soil_cod_new=0)),
 ('nitrogen_available',dict(nh_nitr=100,p_vol_rate=0,t_factor=1,no_nitr=10,denitrification=2,nitr_n2o=1),dict(nh3_loss=0,nh_available=100,no_available=8,gas_day=3)),
 ('phenology',dict(day=100,p_sowing_day=50,temperature_c=15,p_tbase=5,st_gdd=100,p_gdd_maturity=1000),dict(degree_days=10,gdd_new=110,growth_phase=.11,season_activity=1)),
 ('root_canopy',dict(gdd_new=200,p_root_initial=.1,p_root_rate=.001,p_root_max=.2,growth_phase=.5,p_max_canopy=.9,p_min_canopy=.05),dict(root_new=.2,canopy_new=.9)),
 ('crop_demand',dict(solar_mj_m2_d=10,p_rue=2,canopy_new=.5,p_area=40,water_stress=.8,season_activity=1,p_plant_n_frac=.03,root_new=.5,p_soil_depth=1,nh_available=60,no_available=40,p_root_access_coeff=.1),dict(growth_potential=320,n_demand=9.6,root_access=.5,n_supply=5)),
 ('crop_uptake',dict(n_demand=10,n_supply=6,nh_available=20,no_available=10,growth_potential=100,st_biomass=5),dict(crop_uptake=6,uptake_no=2,uptake_nh=4,growth_actual=60,biomass_new=65,n_stress=.4)),
 ('nitrogen_transport',dict(bottom_drain=100,water_new=100,no_available=10,uptake_no=2,nh_available=20,uptake_nh=4,p_nh_mobile=.05,org_after=100),dict(wash_fraction=1-math.exp(-1),leach_no=8*(1-math.exp(-1)),leach_nh=.8*(1-math.exp(-1)),soil_org_new=100)),
 ('ledger',dict(tank_liquid_n=10,sludge_new=5,soil_org_new=100,soil_nh_new=20,soil_no_new=10,st_cum_input=100,feed_n=24),dict(stock_new=145,cum_input=124)),
]
for i in (1,2,3):
    incoming={'black_n':20,'p_black_org_frac':.5,'black_cod':100} if i==1 else {f'out_org_{i-1}':10,f'out_nh_{i-1}':10,f'out_cod_{i-1}':100}
    REFERENCES.append((f'settle{i}',{**incoming,f'st_tank{i}_org':90,f'st_tank{i}_nh':0,f'st_tank{i}_cod':0,'p_settle_frac':.1},{f'settle_{i}':10,f'org_available_{i}':90,f'nh_available_{i}':10,f'cod_available_{i}':100}))
    REFERENCES.append((f'hydrolysis{i}',{f'org_available_{i}':100,f'nh_available_{i}':10,f'cod_available_{i}':100,'p_hydrolysis':.1,'p_cod_decay':.2,'t_factor':1},{f'hydrolyzed_{i}':100*(1-math.exp(-.1)),f'org_reacted_{i}':100*math.exp(-.1),f'nh_reacted_{i}':110-100*math.exp(-.1),f'cod_reacted_{i}':100*math.exp(-.2)}))
    REFERENCES.append((f'exchange{i}',{'black_q':100,f'p_v{i}':100,f'org_reacted_{i}':100,f'nh_reacted_{i}':50,f'cod_reacted_{i}':200},{f'exchange_{i}':1-math.exp(-1),f'out_org_{i}':100*(1-math.exp(-1)),f'tank_org_{i}_new':100*math.exp(-1),f'out_nh_{i}':50*(1-math.exp(-1)),f'out_cod_{i}':200*(1-math.exp(-1))}))

@pytest.mark.parametrize('node,inputs,expected',REFERENCES,ids=[r[0] for r in REFERENCES])
def test_known_scalar_process_reference(node,inputs,expected):
    actual=calculate(node,inputs)
    for key,value in expected.items():assert actual[key]==pytest.approx(value,rel=1e-12,abs=1e-12),key

def test_scalar_reference_suite_covers_every_process():
    assert {r[0] for r in REFERENCES}=={n['id'] for n in default_definition()['nodes']}

