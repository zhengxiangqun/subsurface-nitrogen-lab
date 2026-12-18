"""Opt-in, graph-native nitrogen speciation and effluent allocation.

Archived definitions are never migrated while loading or replaying a trajectory.
Generated irrigation nodes are ordinary editable functions, not a hidden scheduler.
"""
import copy,math

DEFAULTS=dict(speciation=0,mode=0,max_load=10.,target_theta=.30,rain_credit=1.,active_only=1,root_water=1)
PARAMETERS=dict(speciation='p_input_speciation',mode='p_irrigation_mode',max_load='p_irrigation_max_mm',target_theta='p_irrigation_target_theta',rain_credit='p_irrigation_rain_credit',active_only='p_irrigation_active_only',root_water='p_root_water_mode')

def configure(definition,settings=None,language='zh'):
 from .engine import ModelError
 d=copy.deepcopy(definition);zh=language=='zh';text=lambda a,b:a if zh else b
 options={**(settings_of(d) if d.get('water_management') else DEFAULTS),**(settings or {})}
 if set(options)!=set(DEFAULTS):raise ModelError('Unknown water/speciation setting')
 bounds=dict(speciation=(0,1),mode=(0,2),max_load=(0,1000),target_theta=(0,1),rain_credit=(0,1),active_only=(0,1),root_water=(0,1))
 for key,value in options.items():
  if type(value) not in (int,float) or not math.isfinite(value) or not bounds[key][0]<=value<=bounds[key][1]:raise ModelError('Invalid setting: '+key)
  if key in ('speciation','mode','active_only','root_water') and int(value)!=value:raise ModelError('Setting must be an integer: '+key)
 if not d['parameters']['p_theta_wp']['value']<options['target_theta']<=d['parameters']['p_theta_s']['value']:raise ModelError('Irrigation target must exceed wilting point and not exceed saturation')
 if d.get('water_management'):
  if d.get('septic') and options['speciation']!=1:raise ModelError('Two-stream septic requires explicit measured nitrogen forms')
  for key,value in options.items():
   if d.get('septic') and key=='speciation':continue
   d['parameters'][PARAMETERS[key]]['value']=value
  return d
 nodes={n['id']:n for n in d['nodes']}
 for key in ('source','effluent','soil_receive','water_balance','ledger'):
  if key not in nodes:raise ModelError('Add controls to a model containing '+key)
 def par(key,value,z,e,unit='1',lo=0,hi=1,model='hydrus'):
  d['parameters'][key]=dict(value=value,label=text(z,e),unit=unit,min=lo,max=hi,model=model)
 for key,z,e,unit in [('speciation','输入氮形态模式（0比例/1实测）','Input speciation (0 fractions / 1 measured)','1'),('mode','供水模式（0全量/1限量/2按需）','Allocation (0 full / 1 capped / 2 demand)','1'),('max_load','最大日布水','Maximum daily application','mm/d'),('target_theta','目标体积含水率','Target volumetric water content','m³/m³'),('rain_credit','当日雨量抵扣比例','Same-day rainfall credit','1'),('active_only','仅生长期按需供水','Restrict demand irrigation to active growth','1'),('root_water','根区取水（0历史/1可供水）','Root water (0 archived / 1 available supply)','1')]:
  par(PARAMETERS[key],options[key],z,e,unit,*bounds[key],model='adm1' if key=='speciation' else 'hydrus')
 def out(expr,z,e,unit='g N',kind='nitrogen'):return dict(expr=expr,label=text(z,e),unit=unit,kind=kind)
 fields=d.setdefault('input_fields',[]);known={f['key'] for f in fields}
 for key,z,e in [('nh4_mg_l','输入铵态氮（以N计）','Input ammonium as N'),('no3_mg_l','输入硝态氮（以N计）','Input nitrate as N')]:
  if key not in known:fields.append(dict(key=key,label=text(z,e),unit='mg N/L',default=0.,min=0,max=1e5))
 source=nodes['source']['outputs'];old_org=source['grey_org']['expr'];old_black=source['black_n']['expr'];old_grey=source['grey_n']['expr'];old_nh=source['grey_nh']['expr']
 legacy_no='0'
 if 'soil_no_in' in source:
  source['legacy_source_nitrate']=source.pop('soil_no_in');legacy_no='legacy_source_nitrate'
 elif any('soil_no_in' in n['outputs'] for n in d['nodes']):raise ModelError('A custom nitrate producer already exists; connect it explicitly before adding allocation')
 source['source_no3']=out(f'q_l_d*no3_mg_l/1000 if p_input_speciation>0.5 else {legacy_no}','原水硝态氮直通','Conservative source nitrate')
 source['black_n']['expr']=f'({old_black}) if p_input_speciation<0.5 else (feed_n-source_no3)*p_black_n_share'
 source['grey_n']['expr']=f'({old_grey}) if p_input_speciation<0.5 else feed_n-source_no3-black_n'
 source['black_org_input']=out('black_n*p_black_org_frac if p_input_speciation<0.5 else q_l_d*(tn_mg_l-nh4_mg_l-no3_mg_l)*p_black_n_share/1000','黑水有机氮入池','Blackwater organic input')
 source['black_nh_input']=out('black_n-black_org_input','黑水铵氮入池','Blackwater ammonium input')
 source['grey_org']['expr']=f'({old_org}) if p_input_speciation<0.5 else q_l_d*(tn_mg_l-nh4_mg_l-no3_mg_l)*(1-p_black_n_share)/1000'
 source['grey_nh']['expr']=f'({old_nh}) if p_input_speciation<0.5 else grey_n-grey_org'
 for key,meta in nodes['settle1']['outputs'].items():
  meta['expr']=meta['expr'].replace('black_n * p_black_org_frac','black_org_input').replace('black_n*p_black_org_frac','black_org_input').replace('black_n * (1 - p_black_org_frac)','black_nh_input').replace('black_n*(1-p_black_org_frac)','black_nh_input')
 source_principle=text('实测模式要求NH₄-N+NO₃-N≤TN，其余为有机氮当量。三格简化模型未表示硝态氮厌氧反应，NO₃保守直通后续布水；不把它隐式改成有机氮。','Measured mode requires NH4-N + NO3-N <= TN; the remainder is organic-equivalent N. Nitrate passes conservatively through the simplified pretreatment, which has no nitrate reaction or storage.')
 nodes['source']['principle']=source_principle
 eff=nodes['effluent']['outputs']
 for old,new in [('soil_org_in','distribution_org'),('soil_nh_in','distribution_nh'),('soil_cod_in','distribution_cod'),('soil_water_mm','distribution_water_mm')]:
  if old not in eff:raise ModelError('Missing distribution output: '+old)
  eff[new]=eff.pop(old)
  eff[new]['label']=text('待分配'+{'org':'有机氮','nh':'铵态氮','cod':'COD','water_mm':'水深'}[new[13:]],'Before allocation: '+{'org':'organic N','nh':'ammonium N','cod':'COD','water_mm':'water depth'}[new[13:]])
 eff['distribution_no']=out('source_no3','待分配硝态氮','Nitrate before allocation')
 eff['effluent_tn']['expr']='(distribution_org+distribution_nh+distribution_no)*1000/max(q_l_d+extra_water_l_d,1e-9)'
 canopy='canopy_growing' if d.get('plant_management') else 'st_canopy'
 active='season_activity>0 and temperature_activity>0' if d.get('plant_management') else 'season_activity>0'
 demand=dict(irrigation_pet=out(f'pet_mm*({canopy}+(1-{canopy})*p_evap_fraction)','需求蒸散','Demand ET','mm','water'),irrigation_active=out(f'1 if p_irrigation_active_only<0.5 or ({active}) else 0','供水生长期许可','Active-growth permission','1','forcing'),irrigation_need_mm=out('max(0,p_irrigation_target_theta*p_soil_depth*1000-st_soil_water-rain_mm*p_irrigation_rain_credit+irrigation_pet)','补足目标水量','Water needed to reach target','mm','water'))
 allocation=dict(applied_water_mm=out('distribution_water_mm if p_irrigation_mode<0.5 else min(distribution_water_mm,p_irrigation_max_mm) if p_irrigation_mode<1.5 else min(distribution_water_mm,p_irrigation_max_mm,irrigation_need_mm)*irrigation_active','实际布水深','Applied water depth','mm','water'),application_fraction=out('applied_water_mm/max(distribution_water_mm,1e-12)','布水分配比例','Application fraction','1','water'))
 for species,unit,kind in [('org','g N','nitrogen'),('nh','g N','nitrogen'),('no','g N','nitrogen'),('cod','g COD','carbon')]:allocation['soil_'+species+'_in']=out('distribution_'+species+'*application_fraction','实际入土'+{'org':'有机氮','nh':'铵态氮','no':'硝态氮','cod':'COD'}[species],'Applied '+{'org':'organic N','nh':'ammonium N','no':'nitrate N','cod':'COD'}[species],unit,kind)
 allocation.update(soil_water_mm=out('applied_water_mm','实际入土水深','Actual soil inflow','mm','water'),diverted_n=out('(distribution_org+distribution_nh+distribution_no)*(1-application_fraction)','待其他去向氮','Nitrogen requiring another destination'),diverted_water_l_d=out('(distribution_water_mm-applied_water_mm)*p_area','待其他去向水','Water requiring another destination','L/d','water'),applied_n=out('soil_org_in+soil_nh_in+soil_no_in','实际入土总氮','Total applied N'))
 for ident,z,e,function,outputs in [('irrigation_demand','根区储水与当日需水','Root-zone storage and daily demand','target storage − stored water − credited rain + ET',demand),('irrigation_allocation','按需布水与剩余水氮分流','Irrigation allocation and remaining effluent','min(available, daily cap, demand); proportional mass split',allocation)]:
  d['nodes'].append(dict(id=ident,model='hydrus',title=text(z,e),function=function,description=text('全部输入针脚实际连接；当天计算读取上一日储水及当日天气/冠层，编辑函数可改变调度。未布水不视为去除，单列待处置外排。','All pins participate. Same-day weather/canopy and previous storage drive editable allocation. Unapplied effluent remains an explicit unresolved external destination.'),principle=text('日步状态反馈避免当日循环。按同一比例分配已混合水的各氮形态和COD；不模拟储池、处理或以后自动回用。','Previous-day state feedback avoids a daily cycle. All forms and COD in mixed effluent share the water fraction. No storage tank, treatment or automatic later reuse is implied.'),outputs=outputs))
 if 'soil_no_in' not in nodes['soil_receive']['outputs']['no_pool']['expr']:nodes['soil_receive']['outputs']['no_pool']['expr']+=' + soil_no_in'
 water=nodes['water_balance']['outputs']['actual_trans'];water['expr']=f'({water["expr"]}) if p_root_water_mode<0.5 else min(max(0,(water_accessible-actual_evap)*root_factor),pot_trans)'
 if 'p_cod_half' in d['parameters'] and 'p_cod_half' in nodes.get('denitrification',{}).get('outputs',{}).get('carbon_limit',{}).get('expr',''):
  par('p_cod_reference_area',d['parameters']['p_area']['value'],'COD半饱和库存参考面积','Reference area for COD half saturation','m²',.1,100000,'dndc')
  nodes['denitrification']['outputs']['carbon_limit']['expr']=nodes['denitrification']['outputs']['carbon_limit']['expr'].replace('p_cod_half','(p_cod_half*p_area/p_cod_reference_area)')
 ledger=nodes['ledger']['outputs']
 for state,variable,expr,z,e,unit in [('st_cum_diverted','cum_diverted','st_cum_diverted+diverted_n','累计待其他去向氮','Cumulative unresolved diverted N','g N'),('st_cum_applied_n','cum_applied_n','st_cum_applied_n+applied_n','累计实际入土氮','Cumulative applied N','g N'),('st_cum_diverted_water','cum_diverted_water','st_cum_diverted_water+diverted_water_l_d','累计待其他去向水','Cumulative diverted water','L'),('st_cum_applied_water','cum_applied_water','st_cum_applied_water+soil_water_mm*p_area','累计实际布水','Cumulative applied water','L')]:
  d['states'][state]=dict(value=0.,label=text(z,e),unit=unit,model='ledger');ledger[variable]=out(expr,z,e,unit,'water' if unit=='L' else 'nitrogen');d['commits'][state]=variable;d['model_outputs']['ledger'].append(variable)
 ledger['n_residual']['expr']+='-cum_diverted'
 d['model_outputs']['adm1']=[{'soil_org_in':'distribution_org','soil_nh_in':'distribution_nh','soil_cod_in':'distribution_cod'}.get(k,k) for k in d['model_outputs']['adm1']]+['distribution_no']
 d['model_outputs']['hydrus']+=['soil_org_in','soil_nh_in','soil_no_in','soil_cod_in','soil_water_mm','application_fraction','diverted_n','diverted_water_l_d','irrigation_need_mm']
 d['water_management']=dict(version=1,language=language,parameters=PARAMETERS,scope='Editable daily allocation, no storage/treatment credit for diversion')
 return d

def settings_of(definition):
 return {k:(1 if k=='speciation' and definition.get('septic') else definition['parameters'][v]['value']) for k,v in PARAMETERS.items()} if definition.get('water_management') else dict(DEFAULTS)

def register(app,get_session,persist,bootstrap,language='zh'):
 from .engine import Session,ModelError
 @app.get('/api/management')
 def get():
  s=get_session()
  with s.lock:return dict(enabled=bool(s.model.definition.get('water_management')),revision=s.revision,settings=settings_of(s.model.definition),forcing=copy.deepcopy(s.forcing))
 def candidate(body):
  s=get_session()
  with s.lock:
   if body.get('revision')!=s.revision:raise ModelError('Revision changed; reload settings')
   definition=copy.deepcopy(s.model.definition);rows=copy.deepcopy(body.get('rows',s.forcing));rev=s.revision;name=s.dataset_name
  new=configure(definition,body.get('settings'),language)
  if settings_of(new)['speciation']>0.5 and any('nh4_mg_l' not in row or 'no3_mg_l' not in row for row in rows):raise ModelError('Measured mode requires explicit NH4-N and NO3-N for every day; use the input table')
  if type(body.get('recalculate',False)) is not bool:raise ModelError('recalculate must be boolean')
  test=Session(new,rows,start_worker=False);test.revision=rev+1;test.dataset_name=name
  if body.get('recalculate',False):
   while test.completed<len(test.forcing):
    if not test._step():raise ModelError(str(test.error))
  return s,test,rows,rev
 @app.post('/api/management/isolate')
 def isolate(body:dict):
  _,test,_,_=candidate({**body,'recalculate':True})
  return dict(snapshot=test.snapshot(),definition=test.model.definition,main_session_not_modified=True)
 @app.post('/api/management/apply')
 def apply(body:dict):
  s,test,rows,rev=candidate(body)
  with s.lock:
   if s.revision!=rev or (body.get('rows') is None and s.forcing!=rows):raise ModelError('Inputs changed while applying settings')
   test.model.definition['layout']=copy.deepcopy(s.model.definition['layout'])
   baseline=copy.deepcopy(s.history);s.restore_trajectory(test.export_case());s.baseline=baseline
  persist(archive=True);return bootstrap()
