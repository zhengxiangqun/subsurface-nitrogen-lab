"""Upgrade the generated three-tank graph into an explicit subdaily time domain."""
import ast,copy,math
from .subdaily import DOMAIN

SCHEME='continuous_subdaily_v3'

class ScaleTime(ast.NodeTransformer):
    def visit_Call(self,node):
        node=self.generic_visit(node)
        if isinstance(node.func,ast.Name) and node.func.id=='exp':
            node.args[0]=ast.BinOp(left=node.args[0],op=ast.Mult(),right=ast.Name(id='septic_dt',ctx=ast.Load()))
        return node

def configure(definition,steps=48,language='zh'):
    from .engine import ModelError
    if type(steps) not in (int,float) or not math.isfinite(steps) or steps!=int(steps) or not 1<=steps<=288:raise ModelError('Subdaily steps must be an integer from 1 to 288')
    d=copy.deepcopy(definition);t=lambda z,e:z if language=='zh' else e
    if d.get('septic',{}).get('subdaily'):
        d['parameters']['p_septic_steps']['value']=steps
        return d
    from .septic import EXCHANGE_SCHEME,configure as base,REQUIRED
    if d.get('septic',{}).get('exchange_scheme')!=EXCHANGE_SCHEME:raise ModelError('First explicitly upgrade the legacy mixed-outflow graph to v2')
    # Refuse to reinterpret unrecognised daily formulas as substep kinetics.
    from .default_model import default_definition
    p=d['parameters'];settings=dict(total_volume_l=p['p_septic_volume']['value'],settle_fraction=p['p_settle_frac']['value'],q10=p['p_q10']['value'],nitr_rate=p['p_septic_nitr']['value'],aerobic_cod_rate=p['p_septic_aer']['value'],oxygen_per_n=p['p_septic_oxygen_n']['value'],cod_per_n=p['p_septic_cod_n']['value'])
    for key in REQUIRED:
        if key not in settings:settings[key]=p['p_septic_'+key]['value']
    reference={n['id']:n for n in base(default_definition(),settings,language)['nodes']}
    members=[n for n in d['nodes'] if n['model']=='adm1' and n['id']!='effluent']
    for n in members:
        if n['id'] not in reference:raise ModelError('Custom pretreatment node requires explicit subdaily conversion: '+n['id'])
        for key,value in n['outputs'].items():
            original=reference[n['id']]['outputs'].get(key)
            if not original or ast.dump(ast.parse(value['expr'],mode='eval'))!=ast.dump(ast.parse(original['expr'],mode='eval')):
                raise ModelError('Custom daily formula requires explicit rate/time-step review: '+key)
    p['p_septic_steps']=dict(value=steps,label=t('三格每日子步数','Tank substeps per day'),unit='1',min=1,max=288,model='adm1')
    d['states']['st_septic_elapsed']=dict(value=0.,label=t('三格已完成模拟时间','Tank elapsed simulation time'),unit='d',model='adm1')
    d['commits']['st_septic_elapsed']='septic_clock_new'
    def out(expr,label,unit='1',kind='forcing',aggregation='last'):
        return dict(expr=expr,label=label,unit=unit,kind=kind,aggregation=aggregation)
    clock=dict(id='septic_clock',model='adm1',time_domain=DOMAIN,title=t('三格子日步时钟','Tank subdaily clock'),function='Δt=1/N; tnew=told+Δt',description=t('日内驱动按已给定的当日值连续供给，不生成未经测量的小时波动。每个子步都重新计算实际图中函数与状态提交接线。','Drivers are continuous and piecewise constant within each supplied daily record. No unmeasured hourly pattern is invented. Each substep evaluates the actual graph functions and state-commit links.'),principle=t('所有流入、反应、供氧和流出以同一个Δt推进；子日状态独立保存在工作缓存，整日通过守恒检查后提交。','One dt advances all inlets, reactions, oxygen budgets and outlets. Working subdaily states commit to the main session only after daily physical checks.'),outputs=dict(septic_dt=out('1/p_septic_steps','Δt','d'),septic_clock_new=out('st_septic_elapsed+septic_dt','t','d'),septic_water_in_step=out('(bw_q_l_d+gw_q_l_d)*septic_dt',t('子步总进水','Substep water input'),'L','water','sum'),septic_water_out_step=out('septic_q3*septic_dt',t('子步第三格出水','Substep chamber 3 water'),'L','water','sum')))
    d['nodes'].insert(0,clock)
    for n in members:
        n['time_domain']=DOMAIN
        for key,meta in n['outputs'].items():
            meta['aggregation']='last'
            if n['id']=='source' and key not in ('black_q','t_factor'):
                # All source mass transfers have units g; aliases already read
                # their scaled source, so only primitive conversions get dt.
                if key in ('bw_org','bw_nh','bw_no','bw_cod','gw_org','gw_nh','gw_no','gw_cod','feed_n','aggregate_nh','aggregate_no','aggregate_cod'):
                    meta['expr']='('+meta['expr']+')*septic_dt'
                meta['aggregation']='sum'
            if n['id'].startswith('hydrolysis'):
                tree=ScaleTime().visit(ast.parse(meta['expr'],mode='eval'));meta['expr']=ast.unparse(ast.fix_missing_locations(tree))
                if key=='oxygen_fraction_1':meta['expr']=meta['expr'].replace('first_oxygen_g_d','(first_oxygen_g_d*septic_dt)')
                if key.startswith(('hydrolyzed_','aerobic_potential_','nitr_potential_','aerobic_cod_','tank_nitr_','septic_gas_','cod_anaerobic_','cod_gas_')):meta['aggregation']='sum'
            if n['id'].startswith('settle'):
                if key.startswith('settle_'):
                    meta['expr']=meta['expr'].replace('*p_settle_frac','*(1-(1-p_settle_frac)**septic_dt)');meta['aggregation']='sum'
            if n['id'].startswith('exchange'):
                i=n['id'][-1];q='black_q' if i!='3' else 'septic_q3'
                if key==f'exchange_{i}':meta['expr']=f'{q}*septic_dt/(septic_v{i}+{q}*septic_dt)'
                if key.startswith('out_'):meta['aggregation']='sum'
        if n['id'].startswith(('hydrolysis','exchange','settle')):
            n['principle']=n['description']=t('在每个子日步执行此处可编辑函数；流入为本步积分质量，速率与供氧预算按Δt缩放，状态针脚读取前一子步。通量在日末求和，池内状态取最后子步。','The editable functions run at every substep. Inlets are step-integrated mass, rates/oxygen budgets scale with dt, and state pins read the preceding substep. Transfers sum over the day; pools retain the last substep.')
    eff=next(n for n in d['nodes'] if n['id']=='effluent')
    eff['outputs']['distribution_water_mm']['expr']='(septic_water_out_step+extra_water_l_d)/p_area'
    eff['outputs']['third_effluent_tn']['expr']='(out_org_3+out_nh_3+out_no_3)*1000/max(septic_water_out_step,1e-12)'
    eff['outputs']['effluent_tn']['expr']='(distribution_org+distribution_nh+distribution_no)*1000/max(septic_water_out_step+extra_water_l_d,1e-12)'
    eff['outputs']['third_end_tn']=out('tank_tn_3',t('第三格日末瞬时出水TN','Chamber 3 end-of-day instantaneous TN'),'mg N/L','nitrogen')
    eff['outputs']['third_effluent_tn']['label']=t('第三格全天流量加权出水TN','Chamber 3 daily flow-weighted effluent TN')
    d['model_outputs']['adm1']+=['septic_dt','septic_clock_new','septic_water_in_step','septic_water_out_step','third_end_tn']
    d['septic'].update(version=3,exchange_scheme=SCHEME,subdaily=dict(version=1,steps_parameter='p_septic_steps'),scope='Continuous piecewise-daily inlets with editable subdaily reaction/mixed-outflow stepping; daily flow-weighted outlet and end-of-day concentration remain distinct')
    for m in d['models']:
        if m['id']=='adm1':
            m['principle']=clock['principle'];m['assumptions']=[clock['description']]
    add_whole_budgets(d,language)
    return d

def add_whole_budgets(d,language):
    t=lambda z,e:z if language=='zh' else e
    ledger=next(n for n in d['nodes'] if n['id']=='ledger')['outputs']
    def add(key,expr,label,unit='g COD',kind='carbon'):
        ledger[key]=dict(expr=expr,label=label,unit=unit,kind=kind)
        d['model_outputs']['ledger'].append(key)
    add('cod_input_day','q_l_d*cod_mg_l/1000',t('当日系统COD输入','System COD input'))
    add('cod_loss_day','cod_gas_1+cod_gas_2+cod_gas_3+cod_resp+denitrification*p_cod_per_n',t('当日已计COD消耗','Represented daily COD consumption'))
    add('cod_divert_day','distribution_cod-soil_cod_in',t('当日分流COD','Diverted COD'))
    add('cod_stock_new','tank_cod_1_new+tank_cod_2_new+tank_cod_3_new+soil_cod_new',t('系统COD库存','System COD inventory'))
    for suffix,expr,label in [('cod_input','cod_input_day','累计COD输入'),('cod_loss','cod_loss_day','累计COD消耗'),('cod_divert','cod_divert_day','累计分流COD')]:
        state='st_cum_'+suffix;d['states'][state]=dict(value=0.,label=t(label,suffix),unit='g COD',model='ledger')
        add('cum_'+suffix,state+'+'+expr,t(label,suffix));d['commits'][state]='cum_'+suffix
    add('system_cod_residual','initial_cod+cum_cod_input-cod_stock_new-cum_cod_loss-cum_cod_divert',t('全系统COD残差','Whole-system COD residual'))
