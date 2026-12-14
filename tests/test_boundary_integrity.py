from backend.default_model import default_definition, demo_forcing
from backend.engine import Session

def test_wrong_inflow_conversion_fails_independent_boundary_check():
    definition=default_definition()
    node=next(n for n in definition['nodes'] if n['id']=='effluent')
    node['outputs']['soil_water_mm']['expr']='2*(q_l_d+extra_water_l_d)/p_area'
    session=Session(definition,demo_forcing(1),start_worker=False)
    for _ in range(25):
        if not session._step():break
    assert session.error is not None
    assert session.completed==0
    assert abs(session.state['st_soil_water']-definition['states']['st_soil_water']['value'])<1e-12
