"""Explicit two-stream, three-chamber graph; no field-data imputation.

Daily pulse mixing/reaction/exchange approximation, not ADM1 or a DO PDE.
Chamber 1 has a supplied oxygen budget; chambers 2/3 have zero aerobic rates.
Nitrate reduction is anoxic even where the chamber is labelled anaerobic.
"""
import copy, math

EXCHANGE_SCHEME='implicit_mixed_outflow_v2'

def upgrade_exchange(definition,language='zh'):
 """Explicitly migrate generated v1 exchanges; preserve custom functions or refuse.

At dt=1 d, Mnew=A/(1+Q/V), Mout=(Q/V)*Mnew. This is a
backward-Euler mixed-outflow balance, not an exact daily mean CSTR solution.
Reaction/sedimentation remain a split daily approximation.
"""
 from .engine import ModelError
 d=copy.deepcopy(definition);t=lambda z,e:z if language=='zh' else e
 if not d.get('septic'):raise ModelError('This case has no explicit three-chamber model')
 if d['septic'].get('exchange_scheme')==EXCHANGE_SCHEME:return d
 nodes={n['id']:n for n in d['nodes']}
 for i in range(1,4):
  q='black_q' if i<3 else 'septic_q3';n=nodes[f'exchange{i}']
  expected=f'1-exp(-{q}/septic_v{i})'
  if ''.join(n['outputs'][f'exchange_{i}']['expr'].split())!=expected:raise ModelError(f'Chamber {i} exchange was customized; review it manually instead of replacing it')
  for k in ('org','nh','no','cod'):
   for key,expr in [(f'out_{k}_{i}',f'{k}_reacted_{i}*exchange_{i}'),(f'tank_{k}_{i}_new',f'{k}_reacted_{i}-out_{k}_{i}')]:
    if ''.join(n['outputs'][key]['expr'].split())!=expr:raise ModelError(f'Customized outlet/inventory {key}; migration refused')
  n['outputs'][f'exchange_{i}']['expr']=f'{q}/(septic_v{i}+{q})'
  n['function']='Mⁿ⁺¹=A/(1+QΔt/V); Mout=QΔt·Mⁿ⁺¹/V, Δt=1 d'
  n['description']=n['principle']=t('固定满池、完全混合的流出质量采用后向欧拉离散：A为本格混合/反应后总可分配质量，M新=A/(1+QΔt/V)，M出=QΔt·M新/V，Δt=1天。因此本离散步的出水浓度等于日末池内浓度；流入=流出、各形态质量守恒。该日步出水浓度是数值通量所用浓度，不冒充精确逐时出水平均值；反应仍按日分步近似。','Fixed full, completely mixed outflow uses backward Euler: Mnew=A/(1+QΔt/V), Mout=QΔt*Mnew/V, Δt=1 day. The step outflow concentration equals the end inventory concentration. This flux quadrature is not an exact daily mean; reactions remain split daily approximations.')
 eff=nodes['effluent']['outputs']
 eff['septic_has_outflow']=dict(expr='1 if septic_q3>0 else 0',label=t('第三格是否有出水','Chamber 3 has outflow'),unit='1',kind='water')
 eff['effluent_tn']['label']=t('待分配混合水TN（补水后）','Mixed TN before allocation, after supplemental water')
 fields={
  'field_water_l_d':('soil_water_mm*p_area',t('实际进入LEACH FIELD的水量','Actual leach-field water'),'L/d','water'),
  'field_n_g_d':('soil_org_in+soil_nh_in+soil_no_in',t('实际进入LEACH FIELD的总氮质量','Actual leach-field N mass'),'g N','nitrogen'),
  'field_has_flow':('1 if field_water_l_d>0 else 0',t('是否实际布水','Actual field application'),'1','water'),
  'field_tn':('field_n_g_d*1000/max(field_water_l_d,1e-12)',t('实际LEACH FIELD布水TN','Actual leach-field TN'),'mg N/L','nitrogen'),
 }
 if 'leach_field_boundary' in nodes:raise ModelError('A custom leach-field boundary already exists')
 d['nodes'].append(dict(id='leach_field_boundary',model='hydrus',title=t('LEACH FIELD实际水氮边界','Actual leach-field water/N boundary'),function='Cfield=1000·Napplied/Qapplied',description=t('读取分配后实际入土水量与三种氮形态；有布水时计算TN，无布水时浓度显示未定义。','Reads allocated soil water and three N forms. TN is defined only when actual applied water is positive.'),principle=t('第三格出水经无氮补水后可稀释；均匀混合水的比例分流改变质量和水量，不改变有水支路浓度。Q=0时field_has_flow=0，field_tn数值占位0不能解释为实测零浓度。','Supplemental N-free water can dilute effluent. Proportional diversion changes mass and water, not concentration of a flowing branch. At Q=0 the flow flag is zero: numeric TN=0 is an undefined-value placeholder, not a measured zero.'),outputs={k:dict(expr=e,label=z,unit=u,kind=c) for k,(e,z,u,c) in fields.items()}))
 d['model_outputs']['hydrus']+=list(fields);d['model_outputs']['adm1'].append('septic_has_outflow')
 for n in d['nodes']:
  if n['model']=='adm1':
   for key in ('principle','description'):
    n[key]=n.get(key,'').replace('日脉冲混合→反应→交换近似','逐日反应与连续混合流出离散近似').replace('Daily pulse mixing/reaction/exchange approximation','Daily reaction and mixed-outflow discretization')
 for model in d['models']:
  if model['id']=='adm1':
   model['assumptions']=[t('等有效水深、固定满池，混合流出后向欧拉离散；日反应分步近似仍需步长与驻留时间验证。','Equal effective liquid depths, fixed full tanks and implicit mixed outflow; split daily reactions still require time-step and residence-time validation.')]
   model['principle']=nodes['hydrolysis1']['principle']
   model['equations']+=['latex:M^{n+1}=\\frac{A}{1+Q\\Delta t/V}',r'latex:M_{out}=Q\Delta t\frac{M^{n+1}}{V}']
 d['septic'].update(version=2,exchange_scheme=EXCHANGE_SCHEME,scope='Backward-Euler mixed outflow at dt=1 day with split daily reactions; no exact continuous-reaction or daily-mean claim')
 return d

STREAM_FIELDS = [(p+'_'+k, z+' '+label, unit) for p,z in [('bw','厕所黑水'),('gw','灰水')]
                 for k,label,unit in [('q_l_d','流量','L/d'),('tn_mg_l','TN','mg N/L'),('nh4_mg_l','NH₄-N','mg N/L'),('no3_mg_l','NO₃-N','mg N/L'),('cod_mg_l','COD','mg COD/L')]]
TEMPERATURE_FIELDS=[(f'tank{i}_temperature_c',f'第{i}格液温','℃') for i in range(1,4)]
REQUIRED = ['total_volume_l','settle_fraction','q10','nitr_rate','aerobic_cod_rate','oxygen_per_n','cod_per_n'] + [f'{k}{i}' for i in range(1,4) for k in ['hydrolysis','cod_decay','denit']]

def validate_rows(rows):
 from .engine import ModelError
 for index,r in enumerate(rows):
  for p in ('bw','gw'):
   if r[p+'_nh4_mg_l']+r[p+'_no3_mg_l']>r[p+'_tn_mg_l']+1e-10:raise ModelError(f'Day {index+1}: {p} NH4 + NO3 exceeds TN')
  q=r['bw_q_l_d']+r['gw_q_l_d'];n=sum(r[p+'_q_l_d']*r[p+'_tn_mg_l']/1000 for p in ('bw','gw'))
  if abs(r['q_l_d']-q)>1e-8 or abs(r['q_l_d']*r['tn_mg_l']/1000-n)>1e-8:raise ModelError('Aggregate Q/TN must match the two explicit streams; use prepare_rows')

def prepare_rows(rows):
 """Derive aggregate legacy pins from explicit streams, never infer either stream."""
 from .engine import ModelError, finite
 result=copy.deepcopy(rows)
 for r in result:
  for key in [v[0] for v in STREAM_FIELDS]+['first_oxygen_g_d']:
   if key not in r or not finite(r[key]) or r[key]<0:raise ModelError('Missing explicit inlet/oxygen data: '+key)
  q=r['bw_q_l_d']+r['gw_q_l_d'];r['q_l_d']=q
  for field in ('tn_mg_l','nh4_mg_l','no3_mg_l','cod_mg_l'):
   r[field]=sum(r[p+'_q_l_d']*r[p+'_'+field] for p in ('bw','gw'))/q if q else 0.
 for r in result:
  for key,_,_ in TEMPERATURE_FIELDS:
   if key not in r or not finite(r[key]) or not -10<=r[key]<=60:raise ModelError('Missing/invalid explicit chamber liquid temperature: '+key)
 validate_rows(result)
 return result

def configure(definition,settings,language='zh'):
 from .engine import ModelError
 if definition.get('septic'):raise ModelError('Edit existing graph functions/parameters; do not rebuild an edited septic graph')
 if not isinstance(settings,dict) or set(settings)!=set(REQUIRED):raise ModelError('Explicit septic settings required: '+', '.join(REQUIRED))
 for k,v in settings.items():
  if type(v) not in (int,float) or not math.isfinite(v) or v<0:raise ModelError('Invalid septic setting: '+k)
 if not 1<=settings['total_volume_l']<=1e6 or not 0<=settings['settle_fraction']<=1 or not .1<=settings['q10']<=5 or settings['oxygen_per_n']<=0 or settings['cod_per_n']<=0:raise ModelError('Invalid volume, fraction or stoichiometry')
 from .management import configure as management
 d=management(definition,language=language);zh=language=='zh';t=lambda z,e:z if zh else e
 def output(expr,label,unit='g N',kind='nitrogen'):return dict(expr=expr,label=label,unit=unit,kind=kind)
 def par(key,value,label,unit='1',lo=0.,hi=1e6):d['parameters'][key]=dict(value=value,label=label,unit=unit,min=lo,max=hi,model='adm1')
 def node(ident,title,function,principle,values):return dict(id=ident,model='adm1',title=title,function=function,description=principle,principle=principle,outputs=values)
 nodes={n['id']:n for n in d['nodes']}
 source={}
 for p,z,e in [('bw','厕所黑水','Toilet blackwater'),('gw','灰水','Greywater')]:
  for species,expr,label in [('org',f'{p}_q_l_d*({p}_tn_mg_l-{p}_nh4_mg_l-{p}_no3_mg_l)/1000','organic N'),('nh',f'{p}_q_l_d*{p}_nh4_mg_l/1000','ammonium N'),('no',f'{p}_q_l_d*{p}_no3_mg_l/1000','nitrate N'),('cod',f'{p}_q_l_d*{p}_cod_mg_l/1000','COD')]:
   source[p+'_'+species]=output(expr,t(z,e)+' '+label,'g COD' if species=='cod' else 'g N','carbon' if species=='cod' else 'nitrogen')
 source.update(feed_n=output('q_l_d*tn_mg_l/1000',t('两股来水总氮','Total two-stream N')),black_n=output('bw_org+bw_nh+bw_no',t('厕所黑水总氮','Blackwater N')),grey_n=output('gw_org+gw_nh+gw_no',t('灰水总氮','Greywater N')),black_q=output('bw_q_l_d',t('第一、二格过水量','Chamber 1/2 flow'),'L/d','water'),black_cod=output('bw_cod',t('厕所黑水COD','Blackwater COD'),'g COD','carbon'),grey_org=output('gw_org',t('第三格灰水有机氮','Grey organic N into chamber 3')),grey_nh=output('gw_nh',t('第三格灰水铵氮','Grey ammonium into chamber 3')),source_no3=output('bw_no+gw_no',t('输入硝态氮（实际进入池内）','Influent nitrate entering tanks')),t_factor=output('p_q10**((temperature_c-20)/10)',t('温度倍率','Temperature factor'),'1','forcing'))
 for species,key in [('nh','nh4_mg_l'),('no','no3_mg_l'),('cod','cod_mg_l')]:source['aggregate_'+species]=output('q_l_d*'+key+'/1000','Derived aggregate '+species,'g COD' if species=='cod' else 'g N','carbon' if species=='cod' else 'nitrogen')
 nodes['source'].update(title=t('厕所黑水与灰水独立质量输入','Separate blackwater and greywater inputs'),outputs=source,description=t('两股水独立填写流量、TN、NH₄-N、NO₃-N、COD。黑水进入第一格；灰水仅接入第三格。','Each stream has explicit Q/TN/NH4/NO3/COD. Blackwater enters chamber 1; greywater enters chamber 3.'),principle=t('不从设施最终出水倒推黑灰水；不通过比例拆分混合样。','No back-calculation of separate streams from final facility effluent or mixed samples.'))
 for key in ['p_black_n_share','p_black_q_share','p_black_cod_share','p_black_org_frac','p_grey_org_frac','p_hydrolysis','p_cod_decay','p_input_speciation']:d['parameters'].pop(key,None)
 d['parameters']['p_settle_frac']['value']=settings['settle_fraction'];d['parameters']['p_q10']['value']=settings['q10']
 par('p_septic_volume',settings['total_volume_l'],t('总有效液相容积（等水深2∶1∶3设计）','Total liquid volume (equal-depth 2:1:3 design)'),'L',1)
 par('p_septic_nitr',settings['nitr_rate'],t('第一格硝化速率','Chamber 1 nitrification rate'),'1/d')
 par('p_septic_aer',settings['aerobic_cod_rate'],t('第一格好氧COD速率','Chamber 1 aerobic COD rate'),'1/d')
 par('p_septic_oxygen_n',settings['oxygen_per_n'],t('硝化需氧当量','Nitrification oxygen requirement'),'g O2/g N',.001)
 par('p_septic_cod_n',settings['cod_per_n'],t('反硝化COD当量','Denitrification COD requirement'),'g COD/g N',.001)
 generated=[node('septic_geometry',t('三格有效液相几何','Three-chamber liquid geometry'),'V₁:V₂:V₃ = 2:1:3',t('按等有效水深设计将总液相容积分为2、1、3份；现场总有效容积须测量。灰水在第三格使其Q增加。','Equal effective liquid depths are a design condition, not a field measurement. Greywater increases chamber 3 flow.'),{**{f'septic_v{i}':output(f'p_septic_volume*{ratio}/6',f'V{i}','L','water') for i,ratio in enumerate((2,1,3),1)},'septic_q3':output('bw_q_l_d+gw_q_l_d','Q3','L/d','water')})]
 for i in range(1,4):
  d['parameters'].pop(f'p_v{i}',None)
  for k in ['hydrolysis','cod_decay','denit']:par(f'p_septic_{k}{i}',settings[f'{k}{i}'],t(f'第{i}格{k}常数',f'Chamber {i} {k} rate'),'1/d')
  state=f'st_tank{i}_no';d['states'][state]=dict(value=0.,label=t(f'第{i}格硝态氮',f'Chamber {i} nitrate'),unit='g N',model='adm1');d['mass_states'].append(state);d['commits'][state]=f'tank_no_{i}_new'
  incoming=lambda kind:('bw_'+kind if i==1 else f'out_{kind}_{i-1}')+(' + gw_'+kind if i==3 else '')
  settle={f'settle_{i}':output(f'(st_tank{i}_org+{incoming("org")})*p_settle_frac',t('沉降至污泥库','Settled sludge N'))}
  for kind in ('org','nh','no','cod'):settle[f'{kind}_available_{i}']=output(f'st_tank{i}_{kind}+{incoming(kind)}'+(f'-settle_{i}' if kind=='org' else ''),kind,'g COD' if kind=='cod' else 'g N','carbon' if kind=='cod' else 'nitrogen')
  nodes[f'settle{i}'].update(outputs=settle,title=t(f'第{i}格 · 接水与沉降',f'Chamber {i}: mixing and settling'),principle=t('第三格将第二格出水与灰水合并；各形态分别进入本格反应和交换。沉降只转入污泥库存，不作为氮去除。','Chamber 3 receives chamber 2 effluent plus greywater. Settling transfers N to sludge, not to removal.'))
  v={f'septic_temperature_factor_{i}':output(f'p_q10**((tank{i}_temperature_c-20)/10)','Liquid temperature Q10 factor','1','forcing'),f'hydrolyzed_{i}':output(f'org_available_{i}*(1-exp(-p_septic_hydrolysis{i}*septic_temperature_factor_{i}))','Hydrolysed organic N'),f'org_reacted_{i}':output(f'org_available_{i}-hydrolyzed_{i}','Remaining organic N'),f'nh_hydro_{i}':output(f'nh_available_{i}+hydrolyzed_{i}','Ammonium after hydrolysis')}
  if i==1:
   for key,expr,unit in [('aerobic_potential','cod_available_1*(1-exp(-p_septic_aer*septic_temperature_factor_1))','g COD'),('nitr_potential','nh_hydro_1*(1-exp(-p_septic_nitr*septic_temperature_factor_1))','g N'),('oxygen_fraction','min(1,first_oxygen_g_d/max(aerobic_potential_1+p_septic_oxygen_n*nitr_potential_1,1e-12))','1'),('aerobic_cod','aerobic_potential_1*oxygen_fraction_1','g COD'),('tank_nitr','nitr_potential_1*oxygen_fraction_1','g N')]:v[key+'_1']=output(expr,key,unit,'forcing' if unit=='1' else 'carbon' if unit=='g COD' else 'nitrogen')
  else:v[f'tank_nitr_{i}']=output('0',t('严格无氧：硝化为零','Zero aerobic nitrification'));v[f'aerobic_cod_{i}']=output('0','Zero aerobic COD','g COD','carbon')
  for key,expr,unit in [('nh_reacted',f'nh_hydro_{i}-tank_nitr_{i}','g N'),('cod_pre_denit',f'cod_available_{i}-aerobic_cod_{i}','g COD'),('no_pre_denit',f'no_available_{i}+tank_nitr_{i}','g N'),('septic_gas',f'min(no_pre_denit_{i}*(1-exp(-p_septic_denit{i}*septic_temperature_factor_{i}'+('* (1-oxygen_fraction_1)' if i==1 else '')+f')),cod_pre_denit_{i}/p_septic_cod_n)','g N'),('no_reacted',f'no_pre_denit_{i}-septic_gas_{i}','g N'),('cod_after_denit',f'cod_pre_denit_{i}-septic_gas_{i}*p_septic_cod_n','g COD'),('cod_anaerobic',f'cod_after_denit_{i}*(1-exp(-p_septic_cod_decay{i}*septic_temperature_factor_{i}'+('*(1-oxygen_fraction_1)' if i==1 else '')+'))','g COD'),('cod_gas',f'aerobic_cod_{i}+septic_gas_{i}*p_septic_cod_n+cod_anaerobic_{i}','g COD'),('cod_reacted',f'cod_available_{i}-cod_gas_{i}','g COD')]:v[f'{key}_{i}']=output(expr,key,unit,'carbon' if unit=='g COD' else 'gas' if key=='septic_gas' else 'nitrogen')
  nodes[f'hydrolysis{i}'].update(title=t(f'第{i}格 · '+('兼氧反应' if i==1 else '无氧反应'),f'Chamber {i}: '+('facultative reactions' if i==1 else 'oxygen-free reactions')),function='Hydrolysis → O₂-limited oxidation → NO₃ reduction → anaerobic COD decay',outputs=v,principle=t('日脉冲混合→反应→交换近似，非完整ADM1。第一格以明确供给的有效需氧预算竞争分配好氧COD与硝化；第二、三格不供氧且不硝化。有硝酸盐时的还原属于缺氧反硝化，受COD当量限制；不把无氧直接当作全部氮去除。未模拟DNRA、菌体、甲烷和动态DO。','Daily pulse mixing/reaction/exchange approximation, not full ADM1. Chamber 1 shares an explicit available oxygen budget between COD oxidation and nitrification. Chambers 2/3 have no aerobic reactions. Nitrate reduction is anoxic and COD limited. No DNRA, biomass, methane or dynamic DO balance.'))
  exch=nodes[f'exchange{i}']['outputs'];exch[f'exchange_{i}']['expr']=f'1-exp(-'+('black_q' if i<3 else 'septic_q3')+f'/septic_v{i})'
  for key,expr in [(f'out_no_{i}',f'no_reacted_{i}*exchange_{i}'),(f'tank_no_{i}_new',f'no_reacted_{i}-out_no_{i}'),(f'tank_tn_{i}',f'(tank_org_{i}_new+tank_nh_{i}_new+tank_no_{i}_new)*1000/septic_v{i}')]:exch[key]=output(expr,key,'mg N/L' if key.startswith('tank_tn') else 'g N')
  generated.extend([nodes[f'settle{i}'],nodes[f'hydrolysis{i}'],nodes[f'exchange{i}']])
 eff=nodes['effluent']['outputs']
 for kind in ('org','nh','cod','no'):eff['distribution_'+kind]=output('out_'+kind+'_3','Final chamber effluent '+kind,'g COD' if kind=='cod' else 'g N','carbon' if kind=='cod' else 'nitrogen')
 eff['tank_liquid_n']['expr']='+'.join(f'tank_{k}_{i}_new' for i in range(1,4) for k in ('org','nh','no'))
 eff['third_effluent_tn']=output('(out_org_3+out_nh_3+out_no_3)*1000/max(septic_q3,1e-12)',t('第三格出水TN（补水前）','Chamber 3 effluent TN before supplemental water'),'mg N/L')
 eff['pretreatment_gas']=output('septic_gas_1+septic_gas_2+septic_gas_3','Pretreatment gaseous N','g N','gas')
 eff['pretreatment_n_residual']=output('+'.join(f'st_tank{i}_{k}' for i in range(1,4) for k in ('org','nh','no'))+'+st_sludge+feed_n-tank_liquid_n-sludge_new-distribution_org-distribution_nh-distribution_no-pretreatment_gas','Independent pretreatment N residual')
 eff['pretreatment_cod_residual']=output('+'.join(f'st_tank{i}_cod' for i in range(1,4))+'+bw_cod+gw_cod-'+ '-'.join(f'(tank_cod_{i}_new+cod_gas_{i})' for i in range(1,4))+'-distribution_cod','Pretreatment COD residual','g COD','carbon')
 nodes['effluent'].update(title=t('第三格出水→布水→土壤','Chamber 3 effluent → irrigation → soil'),principle=t('灰水已在第三格反应，仅将第三格出水送往土壤；不得再次叠加灰水。总氮含有机、铵态、硝态氮。','Greywater is already processed in chamber 3; only chamber 3 effluent is delivered downstream. Never add greywater twice.'))
 next(n for n in d['nodes'] if 'gas_day' in n['outputs'])['outputs']['gas_day']['expr']+='+pretreatment_gas'
 d['nodes']=[nodes['source'],*generated,nodes['effluent']]+[n for n in d['nodes'] if n['model']!='adm1']
 fields=d.setdefault('input_fields',[])
 for f in fields:
  if f['key'] in ('q_l_d','tn_mg_l','nh4_mg_l','no3_mg_l','cod_mg_l'):f.update(derived=True,required=False,label=f['label']+t('（自动汇总）',' (derived aggregate)'))
 for key,label,unit in STREAM_FIELDS+TEMPERATURE_FIELDS+[('first_oxygen_g_d','第一格有效可用氧预算','g O2/d')]:fields.append(dict(key=key,label=label if zh else key,unit=unit,default=None,min=-10 if key.endswith('temperature_c') else 0,max=60 if key.endswith('temperature_c') else 1e9,required=True))
 d['model_outputs']['adm1']+=['third_effluent_tn','aggregate_nh','aggregate_no','aggregate_cod','black_n','grey_n','black_cod','grey_org','grey_nh','source_no3','pretreatment_gas','pretreatment_n_residual','pretreatment_cod_residual']+[f'tank_tn_{i}' for i in range(1,4)]
 for m in d['models']:
  if m['id']=='adm1':m.update(description=t('黑水依次经三格，灰水接入第三格；硝态氮实际入池，独立记录气态和污泥氮。','Blackwater through all chambers; greywater into chamber 3; nitrate storage and gas/sludge ledgers.'),equations=['latex:V_1:V_2:V_3=2:1:3',r'latex:Q_1=Q_2=Q_b,\quad Q_3=Q_b+Q_g','latex:M_{in}=M_{liquid}+M_{sludge}+M_{out}+M_{gas}'],assumptions=[t('等有效水深；固定满池；日脉冲混合反应交换，需停留时间试验验证。','Equal effective liquid depths; fixed full tanks; daily pulse approximation requires residence-time validation.')],title=t('三格化粪池：兼氧/无氧/灰水无氧','Three chambers: facultative / anaerobic / greywater anaerobic'),principle=nodes['hydrolysis1']['principle'])
 d['water_management']['parameters']={k:v for k,v in d['water_management']['parameters'].items() if k!='speciation'}
 for n in d['nodes']:
  if n['model']=='adm1':n['description']=n.get('principle',n['description'])
 d['septic']=dict(version=1,entry='raw_blackwater',grey_entry=3,ratio=[2,1,3],ratio_basis='equal_effective_liquid_depth_design',language=language,scope='Daily pulse reactor approximation; explicit synthetic or measured inputs required; not calibrated ADM1')
 return upgrade_exchange(d,language)

def register(app,get_session,persist,bootstrap,language='zh'):
 from .engine import Session,ModelError
 @app.get('/api/septic/example')
 def example():
  from .default_model import demo_forcing
  settings={k:.05 for k in REQUIRED};settings.update(total_volume_l=1200.,settle_fraction=.02,q10=2.,oxygen_per_n=4.57,cod_per_n=2.86)
  rows=demo_forcing()
  for r in rows:
   for prefix,q,tn,nh,no,cod in [('bw',100.,100.,50.,5.,500.),('gw',200.,20.,5.,3.,200.)]:
    r.update({prefix+'_q_l_d':q,prefix+'_tn_mg_l':tn,prefix+'_nh4_mg_l':nh,prefix+'_no3_mg_l':no,prefix+'_cod_mg_l':cod})
   r['first_oxygen_g_d']=2.
   for key,_,_ in TEMPERATURE_FIELDS:r[key]=r['temperature_c'] # explicit synthetic equality only
  return dict(settings=settings,rows=prepare_rows(rows),inlet_boundary='raw_blackwater',dataset_name='SYNTHETIC two-stream 2:1:3; not field data')
 @app.get('/api/septic')
 def info():
  s=get_session()
  with s.lock:return dict(enabled=bool(s.model.definition.get('septic')),exchange_scheme=s.model.definition.get('septic',{}).get('exchange_scheme','legacy_pulse'),revision=s.revision,required_settings=REQUIRED,fields=[(k,z if language=='zh' else k,u) for k,z,u in STREAM_FIELDS+TEMPERATURE_FIELDS],forcing=s.forcing,definition=s.model.definition)
 @app.post('/api/septic/upgrade')
 def upgrade(body:dict):
  s=get_session()
  with s.lock:
   if s.revision!=body.get('revision'):raise ModelError('Revision changed')
   revision=s.revision;d=upgrade_exchange(s.model.definition,language);rows=copy.deepcopy(s.forcing);completed=s.completed;baseline=copy.deepcopy(s.history);name=s.dataset_name
  test=Session(d,rows,start_worker=False);test.revision=revision+1;test.dataset_name=name
  while test.completed<completed:
   if not test._step():raise ModelError(str(test.error))
  with s.lock:
   if s.revision!=revision or s.completed!=completed or s.forcing!=rows:raise ModelError('Case changed during migration; pause and retry')
   s.restore_trajectory(test.export_case());s.baseline=baseline
  persist(archive=True);return bootstrap()
 def candidate(body):
  s=get_session()
  with s.lock:
   if s.revision!=body.get('revision'):raise ModelError('Revision changed')
   d=copy.deepcopy(s.model.definition);revision=s.revision
  if body.get('inlet_boundary')!='raw_blackwater':raise ModelError('Full three-chamber mode requires raw toilet blackwater. Measured third-chamber or facility final effluent must not be routed into chamber 1.')
  d=configure(d,body.get('settings'),language)
  if 'subdaily_steps' in body:
   from .septic_continuous import configure as continuous
   d=continuous(d,body['subdaily_steps'],language)
  rows=prepare_rows(body.get('rows',[]))
  test=Session(d,rows,start_worker=False);test.revision=revision+1;test.dataset_name=body.get('dataset_name','Explicit two-stream scenario')
  if type(body.get('recalculate',False)) is not bool:raise ModelError('recalculate must be boolean')
  if body.get('recalculate'):
   while test.completed<len(test.forcing):
    if not test._step():raise ModelError(str(test.error))
  return s,test,revision
 @app.post('/api/septic/isolate')
 def isolate(body:dict):
  _,test,_=candidate({**body,'recalculate':True});return dict(snapshot=test.snapshot(),definition=test.model.definition,main_session_not_modified=True)
 @app.post('/api/septic/apply')
 def apply(body:dict):
  s,test,revision=candidate(body)
  with s.lock:
   if s.revision!=revision:raise ModelError('Revision changed')
   baseline=copy.deepcopy(s.history);s.restore_trajectory(test.export_case());s.baseline=baseline
  persist(archive=True);return bootstrap()

 @app.post('/api/septic/subdaily')
 def subdaily(body:dict):
  from .septic_continuous import configure as continuous
  s=get_session()
  with s.lock:
   if s.running:raise ModelError('Pause before changing the time domain')
   if s.revision!=body.get('revision'):raise ModelError('Revision changed')
   revision=s.revision;completed=s.completed;rows=copy.deepcopy(s.forcing);baseline=copy.deepcopy(s.history);name=s.dataset_name
   d=continuous(s.model.definition,body.get('steps'),language)
  test=Session(d,rows,start_worker=False);test.revision=revision+1;test.dataset_name=name
  target=len(rows) if body.get('isolate') else completed
  while test.completed<target:
   if not test._step():raise ModelError(str(test.error))
  if body.get('isolate'):return dict(snapshot=test.snapshot(),definition=test.model.definition,main_session_not_modified=True)
  with s.lock:
   if s.running or s.revision!=revision or s.completed!=completed or s.forcing!=rows:raise ModelError('Case changed during migration; pause and retry')
   s.restore_trajectory(test.export_case());s.baseline=baseline
  persist(archive=True);return bootstrap()
