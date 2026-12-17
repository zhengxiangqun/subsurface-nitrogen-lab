"""Editable plant calendars compiled into ordinary, connected expression nodes.

One managed plot at a time. Profiles are declared engineering examples, not
cultivar calibration. Physical plant N is inventory; only harvest export leaves.
"""
from __future__ import annotations
import copy,math,re
from datetime import date

TRAITS={
 'tbase':('积温基温','Base temperature','℃',-10,35),
 'gdd_maturity':('成熟/再生目标积温','Maturity/regrowth thermal time','℃·d',50,10000),
 'root_initial':('初始根深','Initial root depth','m',.01,3),
 'root_rate':('单位积温根深增量','Root extension per thermal time','m/(℃·d)',0,.1),
 'root_max':('最大根深','Maximum root depth','m',.01,10),
 'min_canopy':('萌发/再生初始冠层','Initial/regrowth canopy','1',0,1),
 'max_canopy':('最大冠层','Maximum canopy','1',.01,1),
 'rue':('辐射利用效率','Radiation use efficiency','g DM/MJ',0,10),
 'plant_n_frac':('新增干物质氮比例','New dry-matter N fraction','g N/g DM',0,.2),
 'root_access_coeff':('每日根区氮可达比例','Daily accessible root-zone N fraction','1',0,1),
 'opt_temp':('生长温度响应上限','Temperature response plateau','℃',-5,50),
 'shoot_fraction':('地上部占植株库存比例','Shoot fraction of standing inventory','1',0,1),
 'litter_rate':('植株周转一阶常数','Plant turnover rate','1/d',0,1),
 'senescence_rate':('休眠/成熟冠层衰减率','Dormant/mature canopy decline','1/d',0,1),
}
BASE=dict(tbase=5,gdd_maturity=650,root_initial=.08,root_rate=.0004,root_max=.45,min_canopy=.04,max_canopy=.95,rue=1.5,plant_n_frac=.03,root_access_coeff=.23,opt_temp=20,shoot_fraction=.75,litter_rate=.001,senescence_rate=.04)
SPECIES=[
 ('lettuce','生菜/莴苣（叶菜示例）','Lettuce (leafy example)','annual',{}),
 ('spinach','菠菜（叶菜示例）','Spinach (leafy example)','annual',dict(tbase=2,gdd_maturity=550,root_max=.4,plant_n_frac=.035)),
 ('bok_choy','小白菜（叶菜示例）','Bok choy (leafy example)','annual',dict(tbase=5,gdd_maturity=500,root_max=.5)),
 ('tomato','番茄（果菜示例）','Tomato (fruiting example)','annual',dict(tbase=10,gdd_maturity=1600,root_max=1.,rue=1.6,plant_n_frac=.025,shoot_fraction=.7,opt_temp=25)),
 ('pepper','辣椒（果菜示例）','Pepper (fruiting example)','annual',dict(tbase=10,gdd_maturity=1500,root_max=.7,plant_n_frac=.025,opt_temp=25)),
 ('chives','韭菜类（多次收割示例）','Chive-type repeated cutting example','perennial',dict(tbase=4,gdd_maturity=500,root_max=.5,shoot_fraction=.55,litter_rate=.0015)),
 ('grass','草坪/多年生草本（功能组示例）','Perennial turf/herb functional-group example','perennial',dict(tbase=4,gdd_maturity=900,root_max=.8,shoot_fraction=.55,litter_rate=.003,plant_n_frac=.025)),
 ('shrub','观赏灌木（功能组示例）','Ornamental shrub functional-group example','perennial',dict(tbase=5,gdd_maturity=1200,root_max=1.2,rue=.9,plant_n_frac=.018,shoot_fraction=.6,litter_rate=.001)),
 ('custom','自定义植物','Custom plant','annual',{}),
]

def catalog():
 return [dict(id=k,name_zh=z,name_en=e,kind=t,traits={**BASE,**v},evidence='Engineering example; root-depth context: FAO56, Table22; thermal/RUE/N/turnover assumptions require local calibration.',source_url='https://www.fao.org/4/x0490e/x0490e0e.htm',calibrated=False) for k,z,e,t,v in SPECIES]

def example_plan(template='rotation',language='zh'):
 def row(i,plant,start,end,cuts=()):
  profile=next(p for p in catalog() if p['id']==plant)
  return dict(id=i,plant=plant,name=profile['name_zh' if language=='zh' else 'name_en'],kind=profile['kind'],start_day=start,end_day=end,traits=profile['traits'],seed_biomass=0.,seed_n=0.,export_fraction=.85,cuts=[dict(day=d,fraction=.8,export_fraction=.9) for d in cuts])
 rows=[row('spring','lettuce',60,140),row('summer','tomato',141,270),row('autumn','bok_choy',271,365)]
 if template=='regrowth':
  rows=[row('cutting','chives',45,330,(100,160,220,280))];rows[0]['kind']='regrowth'
  rows[0]['name']+='（季末清除示例）' if language=='zh' else ' (season-end clearance example)'
 if template=='perennial':rows=[row('green','grass',60,310,(140,240))]
 if template not in ('rotation','regrowth','perennial'):raise ValueError('Unknown calendar template')
 return dict(origin_date='2025-01-01',cycle_days=365,rows=rows)

def _number(v,lo,hi,name,integer=False):
 if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi or (integer and int(v)!=v):raise ValueError('Invalid calendar value: '+name)
 return int(v) if integer else float(v)

def validate_plan(plan):
 if not isinstance(plan,dict):raise ValueError('Calendar must be an object')
 try:origin=date.fromisoformat(plan['origin_date'])
 except (KeyError,TypeError,ValueError):raise ValueError('Supply a valid calendar origin date')
 cycle=_number(plan.get('cycle_days',0),0,365,'cycle_days',True)
 if cycle not in (0,365):raise ValueError('Cycle must be 0 (absolute days) or a fixed 365-day cycle')
 rows=plan.get('rows');limit=cycle or 3660
 if not isinstance(rows,list) or not 1<=len(rows)<=12:raise ValueError('Calendar requires 1–12 nonoverlapping crop periods')
 clean=[];ids=set()
 for row in rows:
  if not isinstance(row,dict):raise ValueError('Invalid crop period')
  ident=row.get('id','')
  if not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,15}',ident) or ident in ids:raise ValueError('Crop-period IDs must be unique ASCII identifiers (1–16 characters)')
  ids.add(ident);kind=row.get('kind')
  if kind not in ('annual','regrowth','perennial'):raise ValueError('Select annual, regrowth or perennial')
  if row.get('plant') not in {p['id'] for p in catalog()}:raise ValueError('Select a plant or use custom')
  name=row.get('name','')
  if not isinstance(name,str) or not 1<=len(name)<=80:raise ValueError('Plant name requires 1–80 characters')
  start=_number(row.get('start_day'),1,limit,'start_day',True);end=_number(row.get('end_day'),start,limit,'end_day',True)
  traits={k:_number(row.get('traits',{}).get(k),v[3],v[4],k) for k,v in TRAITS.items()}
  if traits['root_initial']>traits['root_max'] or traits['min_canopy']>traits['max_canopy'] or traits['opt_temp']<=traits['tbase']:raise ValueError('Root, canopy or temperature trait bounds are inconsistent')
  seed_b=_number(row.get('seed_biomass',0),0,1e5,'seed_biomass');seed_n=_number(row.get('seed_n',0),0,2e4,'seed_n')
  if (seed_b==0)!=(seed_n==0) or seed_n>seed_b*.2:raise ValueError('Transplant dry matter and N must both be zero or both positive, with N/DM <=0.2')
  cuts=row.get('cuts',[])
  if not isinstance(cuts,list) or len(cuts)>12:raise ValueError('At most 12 cuts per crop period')
  out=[];cutdays=set()
  for cut in cuts:
   d=_number(cut.get('day'),start+1,end-1,'cut day',True)
   if d in cutdays:raise ValueError('Duplicate cut day')
   cutdays.add(d);out.append(dict(day=d,fraction=_number(cut.get('fraction'),0,1,'cut fraction'),export_fraction=_number(cut.get('export_fraction'),0,1,'export fraction')))
  clean.append(dict(id=ident,plant=row['plant'],name=name,kind=kind,start_day=start,end_day=end,traits=traits,seed_biomass=seed_b,seed_n=seed_n,export_fraction=_number(row.get('export_fraction',.85),0,1,'final export fraction'),cuts=sorted(out,key=lambda x:x['day'])))
 sorted_rows=sorted(clean,key=lambda r:r['start_day'])
 if any(a['end_day']>=b['start_day'] for a,b in zip(sorted_rows,sorted_rows[1:])):raise ValueError('Crop periods overlap on the same managed plot')
 return dict(origin_date=origin.isoformat(),cycle_days=cycle,rows=clean)

def export_plan(definition):
 m=definition.get('plant_management')
 if not m:return None
 p=definition['parameters'];rows=[]
 for row in m['rows']:
  value=lambda key:p[key]['value']
  r={k:row[k] for k in ('id','plant','name','kind')}
  r['slot']=row.get('slot',len(rows)+1)
  r.update({k:value(v) for k,v in row['parameters'].items()});r['traits']={k:value(v) for k,v in row['traits'].items()}
  r['cuts']=[{k:value(v) for k,v in c.items()} for c in row['cuts']];rows.append(r)
 return dict(origin_date=m['origin_date'],cycle_days=p['p_crop_cycle_days']['value'],rows=rows)

def validate_definition(definition):
 if not definition.get('plant_management'):return
 validate_plan(export_plan(definition))
 initial_slot=definition['states']['st_plant_slot']['value']
 slots=[r.get('slot',i) for i,r in enumerate(definition['plant_management']['rows'],1)]
 if len(set(slots))!=len(slots) or any(type(v) is not int or not 1<=v<=1000000 for v in slots):raise ValueError('Invalid durable crop-period slots')
 if type(initial_slot) not in (int,float) or initial_slot!=int(initial_slot) or initial_slot not in [0]+slots:raise ValueError('Invalid initial plant period')
 if definition['states']['st_plant_n']['value']>0 and initial_slot==0:raise ValueError('An initial plant N inventory requires an initial plant period')
 if len(set(definition['mass_states']))!=len(definition['mass_states']):raise ValueError('Duplicate physical inventories')
 if 'st_plant_n' not in definition['mass_states']:raise ValueError('Managed plant nitrogen must be physical inventory')
 for key in ('planting_n','harvest_export_n','harvest_residue_n','plant_litter_n','plant_replaced_n','plant_n_new'):
  if not any(key in n['outputs'] for n in definition['nodes']):raise ValueError('Missing physical plant flow: '+key)

def raw_planting_n(definition,day,state):
 """Independent external boundary: calendar/parameters, never edited output N."""
 plan=export_plan(definition)
 if not plan:return 0.
 d=(day-1)%365+1 if plan['cycle_days'] else day
 for i,row in enumerate(plan['rows'],1):
  if d==row['start_day'] and not (row['kind']=='perennial' and state.get('st_plant_slot',0)==row.get('slot',i)):return row['seed_n']*definition['parameters']['p_area']['value']
 return 0.

def build_definition(definition,plan,language='zh'):
 from .default_model import default_definition
 plan=validate_plan(plan);d=copy.deepcopy(definition);zh=language=='zh';old=copy.deepcopy(d);old_m=d.get('plant_management',{});prior=old_m.get('generated_outputs',{})
 legacy=default_definition();legacy_expr={v:o['expr'] for n in legacy['nodes'] for v,o in n['outputs'].items()}
 custom={v:o['expr'] for n in d['nodes'] for v,o in n['outputs'].items() if (v in prior and o['expr']!=prior[v]) or (not old_m and v in legacy_expr and o['expr']!=legacy_expr[v])}
 if old.get('water_management') and not old_m:custom.pop('n_residual',None)
 # Preserve all non-plant processes, parameters, descriptions and layout.
 owned=old_m.get('owned_nodes',[]);d['nodes']=[n for n in d['nodes'] if n['id'] not in owned]
 for k in old_m.get('owned_parameters',[]):d['parameters'].pop(k,None)
 for k in list(TRAITS)+['sowing_day']:d['parameters'].pop('p_'+k,None)
 managed=dict(version=1,origin_date=plan['origin_date'],language=language,rows=[],owned_nodes=[],owned_parameters=[],generated_outputs={},generated_nodes={})
 def text(z,e):return z if zh else e
 def par(key,value,z,e,unit='1',lo=0,hi=1):
  d['parameters'][key]=dict(value=value,label=text(z,e),unit=unit,min=lo,max=hi,model='dssat');managed['owned_parameters'].append(key);return key
 def out(key,expr,z,e,unit='g N',kind='crop'):return key,dict(expr=expr,label=text(z,e),unit=unit,kind=kind)
 def node(key,z,e,function,principle,outputs):
  n=dict(id=key,model='dssat',title=text(z,e),function=function,description=text(*principle),principle=text(*principle),outputs=dict(outputs))
  managed['generated_nodes'][key]=copy.deepcopy(n)
  previous=next((x for x in old['nodes'] if x['id']==key),None)
  reference=old_m.get('generated_nodes',{}).get(key) or next((x for x in legacy['nodes'] if x['id']==key),None)
  if previous and reference:
   for field in ('title','function','description','principle'):
    if field in previous and previous.get(field)!=reference.get(field):n[field]=previous[field]
   for variable,meta in previous['outputs'].items():
    if variable not in n['outputs'] and variable not in reference['outputs']:n['outputs'][variable]=copy.deepcopy(meta)
    elif variable in n['outputs'] and variable in reference['outputs']:
     for field in ('label','unit','kind'):
      if meta.get(field)!=reference['outputs'][variable].get(field):n['outputs'][variable][field]=meta[field]
  existing=next((x for x in d['nodes'] if x['id']==key),None)
  if existing:d['nodes'][d['nodes'].index(existing)]=n
  else:d['nodes'].append(n)
  managed['owned_nodes'].append(key)
  for v,o in n['outputs'].items():managed['generated_outputs'][v]=o['expr']
 par('p_crop_cycle_days',plan['cycle_days'],'日历重复周期（0为不重复）','Calendar cycle (0 = no repeat)','d',0,365)
 node('plant_calendar_day','种植日历时钟','Plant calendar clock','fixed-day periodic calendar',('将主日序映射为本次日历日序。365日重复是固定周期，不自动校正闰年；不重复时可按真实日期安排跨年事件。','Maps the shared clock into a fixed 365-day cycle or absolute simulation day. Leap years require absolute-date events.'),[out('plant_calendar_day','day-p_crop_cycle_days*floor((day-1)/max(1,p_crop_cycle_days)) if p_crop_cycle_days>0 else day','日历日序','Calendar day','d')])
 old_slots={r['id']:r.get('slot',i) for i,r in enumerate(old_m.get('rows',[]),1)}
 next_slot=old_m.get('next_slot',max(old_slots.values(),default=0)+1)
 for row in plan['rows']:
  i=old_slots.get(row['id'])
  if i is None:i=next_slot;next_slot+=1
  prefix='p_plan_'+row['id']+'_';r={k:row[k] for k in ('id','plant','name','kind')};r['slot']=i;r['parameters']={};r['traits']={};r['cuts']=[]
  for key,z,e,unit,hi in [('start_day','种植/萌动日','Planting/spring onset','d',3660),('end_day','收获/生长期末日','Harvest/active-season end','d',3660),('seed_biomass','移栽带入干物质','Transplant dry matter','g DM/m²',1e5),('seed_n','移栽带入氮','Transplant nitrogen','g N/m²',2e4),('export_fraction','终收地上部氮移出比例','Final shoot-N export fraction','1',1)]:
   r['parameters'][key]=par(prefix+key,row[key],row['name']+' · '+z,row['name']+' · '+e,unit,1 if key.endswith('_day') else 0,hi)
  for key,meta in TRAITS.items():r['traits'][key]=par(prefix+key,row['traits'][key],row['name']+' · '+meta[0],row['name']+' · '+meta[1],*meta[2:])
  for j,cut in enumerate(row['cuts'],1):
   r['cuts'].append({k:par(prefix+f'cut{j}_'+k,v,row['name']+f' · 第{j}次收割 '+k,row['name']+f' · cut {j} '+k,'d' if k=='day' else '1',1 if k=='day' else 0,3660 if k=='day' else 1) for k,v in cut.items()})
  managed['rows'].append(r);start=r['parameters']['start_day'];end=r['parameters']['end_day'];cuts=r['cuts']
  choice=lambda key:(' + '.join(f"({c[key]} if plant_calendar_day=={c['day']} else 0)" for c in cuts) or '0')
  node('plant_period_'+row['id'],row['name']+' · 事件时序',row['name']+' · event sequence','calendar events',('日期参数经条件函数生成真实种植、生长、收割及终止信号；所有日期和比例均接入函数针脚。多年生生长期末进入休眠并保留根/植株库存。','Date parameters generate actual sowing, growth, cutting and termination signals. Perennials retain standing inventory outside the active season.'),[
   out(f'period_{i}',f'1 if {start}<=plant_calendar_day<={end} else 0','本期生长期','Active period','1'),
   out(f'start_{i}',f'1 if plant_calendar_day=={start} else 0','本期种植/萌动事件','Planting/onset event','1'),
   out(f'end_{i}',f'1 if plant_calendar_day=={end} else 0','本期结束事件','End event','1'),
   out(f'cut_{i}',choice('fraction'),'当日地上部收割比例','Shoot cutting fraction','1'),out(f'cut_export_{i}',choice('export_fraction'),'收割物移出比例','Cut export fraction','1')])
 def select(values,fallback='0',slot='plant_slot'):
  return ''.join(f'{v} if {slot}=={r["slot"]} else ' for r,v in zip(managed['rows'],values))+fallback
 managed['next_slot']=next_slot
 rows=managed['rows'];slots=[r['slot'] for r in rows];perennial=[r['slot'] for r in rows if r['kind']=='perennial'];percond=' or '.join(f'st_plant_slot=={i}' for i in perennial) or '0'
 slot=''.join(f'{i} if period_{i}>0 else ' for i in slots)+'0'
 node('plant_calendar','种植、收割与休眠开关','Planting, cutting and dormancy','calendar selection / state transition',('同一地块各期不重叠；多年生在生长期外保留库存但停止新增生长。新种植替换旧植株时，旧氮全部回归土壤。','Periods share one plot and cannot overlap. Dormant perennials retain inventory. Replacement returns all previous plant N to soil.'),[
  out('calendar_slot',slot,'日历当前生长期编号','Active calendar period','1'),
  out('plant_slot',f'calendar_slot if calendar_slot>0 else st_plant_slot if ({percond}) else 0','当前保留植株编号','Standing plant period','1'),
  out('plant_kind',select([str({'annual':0,'regrowth':1,'perennial':2}[r['kind']]) for r in rows]),'植物生长类型','Plant growth type','1'),
  out('plant_new','1 if calendar_slot>0 and (st_plant_slot!=calendar_slot or (plant_kind<2 and ('+' + '.join(f'start_{i}' for i in slots)+')>0)) else 0','新种植事件','New planting','1'),
  out('plant_season_start',select([f'start_{i}' for i in slots]),'生长期开始','Season onset','1'),
  out('plant_terminal',select([f'end_{r["slot"]}' if r['kind']!='perennial' else '0' for r in rows]),'整株终收事件','Terminal harvest','1'),
  out('plant_cut',select([f'cut_{i}' for i in slots]),'地上部收割比例','Shoot cut fraction','1'),
  out('plant_cut_export',select([f'cut_export_{i}' for i in slots]),'收割物移出比例','Cut export fraction','1')])
 traits=[out('crop_'+k,select([r['traits'][k] for r in rows],str(BASE[k])),meta[0],meta[1],meta[2]) for k,meta in TRAITS.items()]
 for k in ('seed_biomass','seed_n','export_fraction'):
  traits.append(out('crop_'+k,select([r['parameters'][k] for r in rows]),{'seed_biomass':'移栽干物质密度','seed_n':'移栽氮密度','export_fraction':'终收移出比例'}[k],k,{'seed_biomass':'g DM/m²','seed_n':'g N/m²','export_fraction':'1'}[k]))
 node('plant_traits','植物种类与生长参数','Plant selection and traits','profile selection',('当前植物编号选择实际根系、冠层、温度、需氮及周转参数；预设为未现场标定的工程示例，可在参数针脚和函数中修改。','The standing-plant index selects real root, canopy, thermal, N and turnover traits. Presets are uncalibrated engineering examples; parameters and functions remain editable.'),traits)
 # Ordinary pre-growth transfers, connected to soil_receive and growth.
 node('plant_turnover','移栽、换茬及植株周转','Transplant, replacement and turnover','inventory transfers',('移栽氮是明确外部输入；换茬旧植株和自然周转氮回归土壤有机氮。同一质量只扣加一次。','Transplant N is an explicit external input. Replacement and turnover return plant N to soil organic N, with equal subtraction/addition.'),[
  out('plant_replaced_n','st_plant_n if plant_new>0 else 0','换茬还田氮','Replacement residue N'),out('plant_replaced_b','st_biomass if plant_new>0 else 0','换茬干物质','Replacement dry matter','g DM'),
  out('plant_litter_fraction','1-exp(-crop_litter_rate) if plant_slot>0 else 0','日周转分率','Daily turnover fraction','1'),
  out('plant_litter_n','(st_plant_n-plant_replaced_n)*plant_litter_fraction','自然周转还田氮','Turnover residue N'),out('plant_litter_b','(st_biomass-plant_replaced_b)*plant_litter_fraction','周转干物质','Turnover dry matter','g DM'),
  out('planting_n','plant_new*crop_seed_n*p_area','移栽外部输入氮','External transplant N'),out('planting_b','plant_new*crop_seed_biomass*p_area','移栽干物质','Transplant dry matter','g DM'),
  out('plant_n_before','st_plant_n-plant_replaced_n-plant_litter_n+planting_n','生长前植株氮','Plant N before growth'),out('biomass_before','st_biomass-plant_replaced_b-plant_litter_b+planting_b','生长前干物质','Dry matter before growth','g DM')])
 node('phenology','种植年龄、积温与季节发育','Plant age, thermal time and phenology','thermal time / temperature response',('种植日或多年生新生长期重置积温；收割再生在上一日收割提交时重置。年生植物达成熟门槛关闭新增生长，再生和多年生类型不因首次成熟门槛永久关闭。','Planting/season onset resets thermal time; regrowth cuts reset it at commit. Annuals stop new growth at maturity. Regrowth/perennial types do not permanently stop at the first maturity threshold.'),[
  out('plant_age','1 if plant_new>0 else st_plant_age+1 if plant_slot>0 else 0','种植后天数','Days after planting','d'),
  out('degree_days','max(0,temperature_c-crop_tbase) if calendar_slot>0 else 0','当日有效积温','Daily thermal time','℃·d','forcing'),
  out('gdd_new','(0 if plant_new>0 or plant_season_start>0 else st_gdd)+degree_days','累计有效积温','Accumulated thermal time','℃·d'),
  out('growth_phase','clamp(gdd_new/crop_gdd_maturity,0,1)','发育阶段','Development fraction','1'),
  out('temperature_activity','clamp((temperature_c-crop_tbase)/(crop_opt_temp-crop_tbase),0,1)','温度生长倍率','Temperature growth multiplier','1'),
  out('season_activity','1 if calendar_slot>0 and (plant_kind>0 or gdd_new<crop_gdd_maturity) else 0','生长开关','Growth switch','1'),
  out('plant_dormant','1 if plant_slot>0 and (calendar_slot==0 or temperature_activity<=0) else 0','休眠标志','Dormancy flag','1')])
 node('root_canopy','根系、冠层与收割后结构','Roots, canopy and post-cut structure','root persistence / canopy envelope',('年生冠层按发育包络，再生与多年生冠层按积温恢复；停长期冠层指数衰减，根系保留。收割削减冠层，终收清除根冠。','Annual canopy follows a phenological envelope; regrowth/perennial canopy recovers with thermal time. Dormant canopy declines exponentially while roots persist. Cutting reduces canopy; terminal harvest clears roots/canopy.'),[
  out('root_growing','clamp(max(0 if plant_new>0 else st_root_depth,crop_root_initial+crop_root_rate*gdd_new),crop_root_initial,crop_root_max) if plant_slot>0 else 0','当日根深','Root depth during growth','m'),
  out('canopy_target','clamp(crop_max_canopy*sin(pi*growth_phase),crop_min_canopy,crop_max_canopy) if plant_kind==0 else crop_min_canopy+(crop_max_canopy-crop_min_canopy)*(1-exp(-4*gdd_new/crop_gdd_maturity))','积温冠层目标','Thermal-time canopy target','1'),
  out('canopy_growing','canopy_target if season_activity>0 and temperature_activity>0 else st_canopy*exp(-crop_senescence_rate) if plant_slot>0 else 0','当日生长冠层','Canopy during growth','1'),
  out('root_new','0 if plant_terminal>0 else root_growing','次日根深','Committed root depth','m'),out('canopy_new','0 if plant_terminal>0 else canopy_growing*(1-plant_cut)','次日冠层','Committed canopy','1')])
 node('crop_demand','辐射生物量与需氮','Radiation growth and N demand','RUE × canopy × temperature × water',('当前冠层、太阳辐射、温度和水分共同决定新生物量潜力；组织氮比例形成需氮。根区矿质氮与根深决定供给上限。','Actual canopy, solar radiation, temperature and water determine new growth potential. Tissue N fraction sets demand; accessible root-zone mineral N limits supply.'),[
  out('growth_potential','solar_mj_m2_d*crop_rue*canopy_growing*p_area*water_stress*season_activity*temperature_activity','潜在新增干物质','Potential new dry matter','g DM'),out('n_demand','growth_potential*crop_plant_n_frac','当日作物需氮','Daily crop N demand'),out('root_access','clamp(root_growing/p_soil_depth,0,1)','根区深度比例','Root-zone depth fraction','1'),out('n_supply','(nh_available+no_available)*crop_root_access_coeff*root_access','根区可达供氮','Accessible root-zone N')])
 node('crop_uptake','水氮限制吸收与生长','Water/N-limited uptake and growth','min(demand,supply,inventory)',('吸氮从土壤矿质氮转移到植株库存，累计吸氮仅作过程诊断；只有收获移出才是植株对外氮去向。','Uptake transfers soil mineral N into physical plant inventory. Cumulative uptake is a diagnostic; only exported harvest is an external plant N sink.'),[
  out('crop_uptake','min(n_demand,n_supply,nh_available+no_available)','当日实际吸氮','Daily actual crop N uptake'),out('uptake_no','crop_uptake*no_available/max(nh_available+no_available,1e-9)','吸收硝态氮','Nitrate uptake'),out('uptake_nh','crop_uptake-uptake_no','吸收铵态氮','Ammonium uptake'),out('growth_actual','growth_potential if n_demand<=1e-9 else growth_potential*min(1,crop_uptake/n_demand)','实际新增干物质','Actual new dry matter','g DM'),out('n_stress','0 if n_demand<=1e-9 else 1-crop_uptake/n_demand','氮胁迫','N stress','1')])
 node('plant_harvest','收获移出、残体还田与再生','Harvest export, residues and regrowth','proportional stock partition',('收割从地上部按比例移出；终收清除整株，根和未移出的部分回归有机氮。残体进入次日有机氮库存，避免当日循环。多年生生长期末不自动清除。','Cuts remove a fraction of shoots; terminal harvest clears the whole plant, returning roots and nonexported portions to organic N. Harvest residues enter next-day soil storage. Perennials are not automatically cleared at active-season end.'),[
  out('plant_n_preharvest','plant_n_before+crop_uptake','收割前植株氮','Preharvest plant N'),out('biomass_preharvest','biomass_before+growth_actual','收割前干物质','Preharvest dry matter','g DM'),
  out('harvest_remove_fraction','1 if plant_terminal>0 else crop_shoot_fraction*plant_cut','植株总库存移除比例','Whole-plant removal fraction','1'),
  out('harvest_export_fraction','crop_shoot_fraction*crop_export_fraction if plant_terminal>0 else crop_shoot_fraction*plant_cut*plant_cut_export','植株总库存移出系统比例','Whole-plant export fraction','1'),
  out('harvest_export_n','plant_n_preharvest*harvest_export_fraction','收获移出氮','Harvest-exported N'),out('harvest_residue_n','plant_n_preharvest*harvest_remove_fraction-harvest_export_n','收获残体还田氮','Harvest residue N'),out('harvest_biomass','biomass_preharvest*harvest_export_fraction','移出干物质','Exported dry matter','g DM'),
  out('plant_n_new','plant_n_preharvest*(1-harvest_remove_fraction)','次日植株氮库存','Committed plant N inventory'),out('biomass_new','biomass_preharvest*(1-harvest_remove_fraction)','次日站立干物质','Committed standing dry matter','g DM'),
  out('gdd_committed','0 if plant_terminal>0 or (plant_kind>0 and plant_cut>0) else gdd_new','次日发育积温','Committed developmental thermal time','℃·d'),out('plant_slot_new','0 if plant_terminal>0 else plant_slot','次日植株编号','Committed plant period','1'),out('plant_age_new','0 if plant_terminal>0 else plant_age','次日植株年龄','Committed plant age','d')])
 # Connect residue transfers to real soil pools; retain all other user functions.
 byid={n['id']:n for n in d['nodes']}
 for output in byid['water_boundary']['outputs'].values():
  output['expr']=re.sub(r'\bst_root_depth\b','root_growing',re.sub(r'\bst_canopy\b','canopy_growing',output['expr']))
 reference_water=next(n for n in legacy['nodes'] if n['id']=='water_boundary')
 for field,label in [('title',text('水量边界与当日收割前根冠','Water boundary and same-day preharvest roots/canopy')),('description',text('按日历确定当日根冠后计算潜在蒸散，再按独立水量台账求解。','Calendar-derived same-day roots/canopy determine potential ET before the independent water balance is solved.'))]:
  if byid['water_boundary'].get(field)==reference_water.get(field):byid['water_boundary'][field]=label
 byid['water_boundary']['principle']=text('日历先决定当日收割前根深与冠层，再计算潜在蒸散。终收或修剪后的结构提交到下一日；水量仍按原边界与独立台账守恒。','Calendar-derived preharvest roots and canopy drive same-day ET. Post-harvest structures commit to the next day; original water boundaries and independent balances remain in force.')
 byid['soil_receive']['outputs']['org_pool']['expr']='st_soil_org+soil_org_in+plant_litter_n+plant_replaced_n'
 byid['nitrogen_transport']['outputs']['soil_org_new']['expr']='org_after+harvest_residue_n'
 led=byid['ledger']['outputs'];led['stock_new']['expr']='tank_liquid_n+sludge_new+soil_org_new+soil_nh_new+soil_no_new+plant_n_new'
 led['n_residual']['expr']='initial_n+cum_input+cum_plant_input-stock_new-cum_harvest-cum_gas-cum_leach'
 if d.get('water_management'):led['n_residual']['expr']+='-cum_diverted'
 if 'irrigation_demand' in byid:
  for output in byid['irrigation_demand']['outputs'].values():output['expr']=re.sub(r'\bst_canopy\b','canopy_growing',output['expr'])
  # This generated default is updated for the new calendar. Custom logic remains editable.
  activity=byid['irrigation_demand']['outputs']['irrigation_active']
  if activity['expr']=='1 if p_irrigation_active_only<0.5 or (season_activity>0) else 0':activity['expr']='1 if p_irrigation_active_only<0.5 or (season_activity>0 and temperature_activity>0) else 0'
 for key,expr,z,e in [('cum_harvest','st_cum_harvest+harvest_export_n','累计收获移出氮','Cumulative harvest-exported N'),('cum_plant_input','st_cum_plant_input+planting_n','累计移栽输入氮','Cumulative transplant N input'),('cum_residue','st_cum_residue+plant_litter_n+plant_replaced_n+harvest_residue_n','累计残体回归氮（内部）','Cumulative returned residue N (internal)')]:led[key]=out(key,expr,z,e)[1]
 for key,value,label,unit in [('st_plant_n',0,text('植株氮库存','Physical plant N'),'g N'),('st_plant_slot',0,text('上一日植株编号','Previous plant period'),'1'),('st_plant_age',0,text('上一日植株年龄','Previous plant age'),'d'),('st_cum_harvest',0,text('累计收获移出氮','Cumulative harvest N'),'g N'),('st_cum_plant_input',0,text('累计移栽输入氮','Cumulative transplant N'),'g N'),('st_cum_residue',0,text('累计还田氮（内部）','Cumulative residue N (internal)'),'g N')]:d['states'].setdefault(key,dict(value=value,label=label,unit=unit,model='dssat' if not key.startswith('st_cum_') else 'ledger'))
 d['states']['st_biomass']['value']=d['states']['st_biomass']['value'] if old_m else 0;d['states']['st_biomass']['label']=text('站立植株干物质','Standing plant dry matter')
 if not old_m:
  d['states']['st_gdd']['value']=0;d['states']['st_root_depth']['value']=0;d['states']['st_canopy']['value']=0
 if 'st_plant_n' not in d['mass_states']:d['mass_states'].append('st_plant_n')
 d['commits'].update(st_plant_n='plant_n_new',st_plant_slot='plant_slot_new',st_plant_age='plant_age_new',st_gdd='gdd_committed',st_cum_harvest='cum_harvest',st_cum_plant_input='cum_plant_input',st_cum_residue='cum_residue')
 d['model_outputs']['dssat']=['crop_uptake','root_new','canopy_new','biomass_new','n_stress','plant_n_new','harvest_export_n','harvest_residue_n','plant_litter_n','plant_dormant','plant_age','gdd_new']
 d['model_outputs']['ledger']=list(dict.fromkeys(d['model_outputs']['ledger']+['cum_harvest','cum_plant_input','cum_residue']))
 # Inventory/ledger descriptions must match the new control volume.
 byid['ledger']['principle']=text('库存包括植株氮；氮输入为原水与移栽，外排为收获、气损和淋失。累计作物吸氮是内部转移诊断，不再作为外排重复相加。','Inventory includes plant N. Inputs are wastewater and transplants; exports are harvest, gas and leaching. Cumulative uptake is internal and is not added as an external sink.')
 for model in d['models']:
  if model['id']=='dssat':
   model.update(description=text('轮作日历、再生、多年生休眠和真实植株氮库存','Rotation calendar, regrowth, perennial dormancy and physical plant N'),principle=text('种植和收割日期形成可编辑条件函数，选择植物参数并驱动积温、根冠、生物量、吸氮、收获和残体回归。单地块各茬不重叠，多年生休眠保留植株库存。','Editable calendar conditions select plant traits and drive thermal time, roots/canopy, biomass, uptake, harvest and residues. One plot has nonoverlapping periods; dormant perennials retain plant inventory.'),equations=['latex:N_{plant}^{t+1}=N_{plant}^t+N_{seed}+U_N-N_{turnover}-N_{replacement}-N_{harvest}-N_{residue}'],assumptions=[text('预设为工程示例，需按实际品种与场地校准。','Presets are engineering examples requiring cultivar/site calibration.'),text('植株为聚合库存，未实现完整器官碳氮再分配。','Plant inventory is aggregated; full organ-level C/N remobilization is absent.'),text('固定365日重复；跨闰年可用不重复的实际日期事件。','Fixed 365-day repetition; absolute-date events support leap-year scheduling.')])
  if model['id']=='ledger':model.update(principle=byid['ledger']['principle'],equations=['latex:N_0+\\sum N_{waste}+\\sum N_{seed}=N_{stock}+\\sum N_{harvest}+\\sum N_{gas}+\\sum N_{leach}'])
 # Preserve genuinely edited functions. Calendar generated expressions are not
 # immutable: normal graph edits are retained when the calendar is applied again.
 aliases={f'p_{k}':'crop_'+k for k in TRAITS}
 for n in d['nodes']:
  for v,o in n['outputs'].items():
   managed['generated_outputs'].setdefault(v,o['expr'])
   if v in custom:
    expr=custom[v]
    for a,b in aliases.items():expr=re.sub(r'\b'+a+r'\b',b,expr)
    o['expr']=expr
 # Keep legacy constants still used by custom formulas. A planting threshold
 # is not the current calendar clock; replacing one with the other changes meaning.
 for suffix in list(TRAITS)+['sowing_day']:
  key='p_'+suffix
  if key in old['parameters'] and any(re.search(r'\b'+key+r'\b',o['expr']) for n in d['nodes'] for o in n['outputs'].values()):d['parameters'][key]=copy.deepcopy(old['parameters'][key])
 if old_m and old['states'].get('st_plant_slot',{}).get('value',0)>0:
  slot=int(old['states']['st_plant_slot']['value'])
  source=next((r for i,r in enumerate(old_m['rows'],1) if r.get('slot',i)==slot),None)
  if source is None:raise ValueError('Initial plant period is invalid')
  old_id=source['id'];mapping={r['id']:r['slot'] for r in rows}
  if old_id not in mapping:raise ValueError('Cannot delete the period holding the initial plant inventory')
  d['states']['st_plant_slot']['value']=mapping[old_id]
 d['plant_management']=managed
 validate_definition(d)
 return d
