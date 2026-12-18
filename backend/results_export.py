"""Immutable, revision-aware scientific result downloads; no solver is advanced."""
import copy,csv,hashlib,io,json,secrets,threading,time,zipfile
from datetime import datetime,timezone
from .engine import CompiledModel,ModelError

EXTRA={'day':('Simulation day','d'),'revision':('Model revision','1'),'engine_n_residual':('Independent daily nitrogen residual','g N'),'engine_water_residual':('Independent daily water residual','mm')}
SUMMARY=['day','revision','feed_n','effluent_tn','soil_org_in','soil_nh_in','soil_no_in','diverted_n','diverted_water_l_d','soil_water_mm','application_fraction','irrigation_need_mm','cum_diverted','cum_applied_n','cum_diverted_water','cum_applied_water','mineralization','nitrification','denitrification','gas_day','crop_uptake','harvest_export_n','harvest_residue_n','plant_litter_n','planting_n','bottom_drain','actual_evap','actual_trans','water_new','stock_new','cum_input','cum_crop','cum_gas','cum_leach','cum_harvest','cum_plant_input','cum_residue','engine_n_residual','engine_water_residual','n_residual','third_effluent_tn','third_end_tn','field_tn','field_n_g_d','field_water_l_d','system_cod_residual','cum_cod_input','cum_cod_loss','cum_cod_divert','cod_stock_new']
FUNCTION_COLUMNS=['day','revision','model_id','model_label','node_id','node_title','direction','variable_key','variable_label','unit','value','expression']
CELL_COLUMNS=['day','row','column','x_m','depth_m','organic_equivalent_mg_N_l','ammonium_aqueous_mg_N_l','nitrate_aqueous_mg_N_l','pressure_head_m','water_content_m3_m3']
FACE_COLUMNS=['day','axis','row','column','x_m','depth_m','darcy_flux_m_d']


def json_bytes(value):return (json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf-8')


def csv_data(rows,columns=None):
    columns=columns or list(dict.fromkeys(k for row in rows for k in row))
    out=io.StringIO(newline='');writer=csv.writer(out);writer.writerow(columns)
    def literal(v):
        # Preserve numeric values while keeping textual expressions literal in Excel.
        return "'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v
    for row in rows:writer.writerow([literal(row.get(k,'')) for k in columns])
    return out.getvalue().encode('utf-8-sig')


def capture(session,spatial_settings,language):
    with session.lock:
        case=copy.deepcopy(session.export_case());snap=session.snapshot()
        cached=spatial_settings['export'](session.revision,[id(row) for row in session.history])
        case['spatial_config']=cached['config']
    versions=case['trajectory']['revision_definitions']
    models={str(rev):CompiledModel(definition) for rev,definition in versions.items()}
    models.setdefault(str(snap['revision']),CompiledModel(case['definition']))
    history=case['trajectory']['history']
    if any(str(row['revision']) not in models for row in history):raise ModelError('Historical definition missing; cannot label exported results')
    now=datetime.now(timezone.utc).isoformat()
    metadata=dict(schema_version=1,captured_at=now,language=language,dataset_name=case['dataset_name'],revision=snap['revision'],completed_days=snap['completed'],total_days=snap['total'],running_at_capture=snap['running'],partial_day=snap['current_day'] if snap['node_index'] else None,partial_module_count=snap['node_index'],has_results=bool(history or snap['trace']),spatial_day=cached['day'],spatial_target_day=snap['completed'],spatial_status=cached['reason'],scope='Immutable capture. Circuit and 2-D soil are separate control volumes; their inventories/losses must not be added together.')
    observation={key:snap[key] for key in ('running','completed','total','current_day','node_index','steps_per_day','next_node','last_node','state','values','trace','error','revision','last_balance','subdaily')}
    return dict(metadata=metadata,case=case,models=models,observation=observation,spatial=cached['data'])


def dictionary(frozen):
    rows=[]
    for rev,model in frozen['models'].items():
        for key,meta in model.variables.items():
            rows.append(dict(revision=int(rev),key=key,label=meta['label'],unit=meta['unit'],kind=meta.get('kind','calculated'),model=meta.get('model',''),node=meta.get('producer',''),aggregation=meta.get('aggregation','daily'),time_domain=model.nodes.get(meta.get('producer',''),{}).get('time_domain','daily')))
        for key,(label,unit) in EXTRA.items():
            if key not in model.variables:rows.append(dict(revision=int(rev),key=key,label=label,unit=unit,kind='metadata' if key in ('day','revision') else 'independent_balance',model='',node=''))
    return rows


def functions(frozen,rows):
    records=[]
    for row in rows:
        model=frozen['models'][str(row['revision'])];labels={m['id']:m['title'] for m in model.definition['models']}
        for node_id in model.order:
            node=model.nodes[node_id]
            for key in model.dependencies[node_id]:
                meta=model.variables[key]
                records.append(dict(day=row['day'],revision=row['revision'],model_id=node['model'],model_label=labels[node['model']],node_id=node_id,node_title=node['title'],direction='input',variable_key=key,variable_label=meta['label'],unit=meta['unit'],value=row[key],expression=''))
            for out,meta in node['outputs'].items():
                if out not in row:raise ModelError('Committed function result missing: '+out)
                records.append(dict(day=row['day'],revision=row['revision'],model_id=node['model'],model_label=labels[node['model']],node_id=node_id,node_title=node['title'],direction='output',variable_key=out,variable_label=meta['label'],unit=meta['unit'],value=row[out],expression=meta['expr']))
    return records


def spatial_tables(data):
    cells=[];faces=[]
    if not data:return cells,faces
    c=data['config'];dx=c['width']/c['nx'];dz=c['depth']/c['nz'];water=data['water'];conc=data['concentration_mg_l']
    for z in range(c['nz']):
        for x in range(c['nx']):
            cells.append(dict(day=data['day'],row=z,column=x,x_m=(x+.5)*dx,depth_m=(z+.5)*dz,organic_equivalent_mg_N_l=conc[0][z][x],ammonium_aqueous_mg_N_l=conc[1][z][x],nitrate_aqueous_mg_N_l=conc[2][z][x],pressure_head_m=water['head_m'][z][x] if water else '',water_content_m3_m3=water['water_content'][z][x] if water else c['theta']))
    if water:
        for axis,values in [('x',water['qx_m_d']),('z',water['qz_m_d'])]:
            for z,row in enumerate(values):
                for x,value in enumerate(row):faces.append(dict(day=data['day'],axis=axis,row=z,column=x,x_m=(x if axis=='x' else x+.5)*dx,depth_m=(z+.5 if axis=='x' else z)*dz,darcy_flux_m_d=value))
    return cells,faces


def spatial_units(keys):
    counts={'day':'d','substeps':'1','water_steps':'1','newton_iterations':'1','retention':'m³/m³','conductivity':'m/d','velocity':'m/d','diffusion':'m²/d','water_stress':'1','effective_root_depth':'m','water_boundary':'m³/d','uptake_demand':'g N/d'}
    return [dict(key=k,unit=counts.get(k,'m³' if k.startswith('water_') else 'g N'),scope='2-D soil, 1 m perpendicular section thickness; daily transfers are integrated over the reported day') for k in keys]


def build_files(frozen,start,end):
    meta=copy.deepcopy(frozen['metadata']);completed=meta['completed_days']
    if not meta['has_results']:raise ModelError('No calculated results yet; run a day or step a module first')
    if type(start) is not int or type(end) is not int or (completed and not 1<=start<=end<=completed) or (not completed and (start,end)!=(1,0)):raise ModelError('Select a range within the captured committed days')
    history=frozen['case']['trajectory']['history'];rows=[r for r in history if start<=r['day']<=end]
    wide=['day','revision']+sorted(set().union(*(r.keys() for r in rows))-{'day','revision'}) if rows else ['day','revision']
    data=frozen['spatial'];spatial_history=[r for r in data['history'] if start<=r['day']<=end] if data else []
    grid=data if data and start<=data['day']<=end else None
    cells,faces=spatial_tables(grid)
    meta.update(selected_start=start,selected_end=end,exported_circuit_days=len(rows),exported_spatial_days=len(spatial_history),spatial_grid_day=grid['day'] if grid else None,grid_scope='Last actually computed spatial field only; prior spatial fields were not stored. No interpolation or invented daily fields.')
    fun=functions(frozen,rows);units=dictionary(frozen)
    # Trace entries can have different days/revisions during a partial day; retain both.
    module_rows=[]
    for node_id,trace in frozen['observation']['trace'].items():
        model=frozen['models'][str(trace['revision'])];node=model.nodes[node_id]
        for direction in ('inputs','outputs'):
            for key,value in trace[direction].items():module_rows.append(dict(day=trace['day'],revision=trace['revision'],sequence=trace['sequence'],node_id=node_id,node_title=node['title'],direction=direction,key=key,label=model.variables[key]['label'],unit=model.variables[key]['unit'],value=value))
    source_rows=[]
    for r in rows:
        for field in frozen['models'][str(r['revision'])].fields:source_rows.append(dict(day=r['day'],revision=r['revision'],key=field['key'],label=field['label'],unit=field['unit'],value=r[field['key']]))
    catalogue=[dict(revision=int(rev),models=m.definition['models'],nodes=m.definition['nodes']) for rev,m in frozen['models'].items()]
    spatial_json=grid if grid else dict(available=False,cached_day=meta['spatial_day'],selected_start=start,selected_end=end,reason='No completed spatial field within selected days')
    readme='''模拟结果导出 / Simulation results export

子日步导出仅包含当前或最近计算日的实际子步记录；通量为子步积分质量，库存取子步末。逐日函数表中的子日步函数通量为全日累计，不能当成一次函数调用。土壤/作物和供水控制仍以日为接口，不声称全系统子日步收敛。
Subdaily exports retain only the current/latest evaluated day. Transfers are step-integrated; pools are step-end. Daily function rows aggregate subdaily transfers and are not one expression invocation. Soil, crop and irrigation allocation remain daily interfaces.
本包取自同一份固定快照。manifest.json记录捕获时刻、模型修订、电路及二维已完成天数、选定范围和文件SHA256。导出不会运行、暂停或修改模型。
This package is an immutable capture. Export does not advance, pause or modify a model.

daily_results.csv：常用逐日结果及氮水收支。all_daily_values.csv：全部已提交的逐日输入、参数、状态、函数中间量和输出。function_results.csv：按模型、函数、输出展开的实际值及实际公式；历史日使用当时的修订定义。variable_dictionary.csv：对应各修订的名称与单位。actual_daily_drivers.csv：计算当日实际使用的驱动，而非以后改动的驱动表。
Daily and function values use each day's historical definition and actual drivers; variable_dictionary.csv gives units per revision. All daily values are raw calculated numbers, including zero.

current_observation.json与module_snapshot.csv是当前模块观测，可能包含尚未提交的当日值或前一日值；每项保留日期与修订，未混入逐日收支。model_catalog.json包含各修订的函数和原理；case.json含完整模型、驱动、轨迹和二维配置，可在解压后通过“导入完整案例”恢复。
Current module observations retain their own dates/revisions and are separate from committed daily results. Unzip case.json to import the reproducible complete case.
case.json始终保留完整捕获案例；选择日期范围只筛选逐日结果表。The date filter applies to result tables; case.json always retains the complete captured case.

spatial_daily_results.csv为已计算二维日序列；spatial_cells.csv为最后一个实际完成且位于选定范围的网格场，单元中心x与深度单位m，深度向下为正。spatial_fluxes.csv为原始网格面Darcy通量，x向右、z向下为正，单位m/d；行列从0开始。氮浓度以氮计mg N/L；有机氮列是不迁移有机氮当量，并非水相溶解浓度。铵态氮为吸附修正后的水相浓度。旧规定流速模式没有压力水头和Darcy面通量，这些值留空。有机氮库存、植株库存与收获已按模型本身记账。
Spatial cells contain the last actually calculated field within the selected range, not a daily grid archive. Coordinates are cell centres; face fluxes retain original staggered coordinates. Organic N is an immobile equivalent; ammonium and nitrate columns are aqueous concentrations. Legacy prescribed-flow mode has no Richards heads or Darcy faces. Missing/uncomputed fields are empty, not zero.

二维尚未算到的日数、旧修订缓存和选定范围之外的网格场均不会伪作结果。先在二维视图完成所需计算，再重新获取导出快照可取得更新后的空间结果。二维土壤与主电路为独立控制体，其氮水库存和损失不可相加。曲线可由相应CSV时间序列重绘；空间逐日历史场未存储，不凭最终场回填。
Circuit and spatial soil ledgers are separate control volumes and must not be added. Complete desired spatial calculation in its view, then refresh the export capture. Curves can be replotted from daily CSV values.

CSV为UTF-8 BOM，可用Excel打开。表达式等文本以文字导出（必要时加前导单引号）；JSON保留原始表达式。所有数据未增加四舍五入。
st_前缀为当日开始的状态，*_new为次日状态更新输出；Darcy网格面场为最后水流子步末的通量，不是日平均。st_ variables are beginning-of-day states and *_new values update next-day states. Darcy face fields are end-of-final-substep fluxes, not daily means.
CSV uses UTF-8 BOM and literal text cells; JSON retains original expressions. Numeric values are not rounded.
'''
    files={'README.txt':readme.encode('utf-8'),'daily_results.csv':csv_data(rows,[k for k in SUMMARY if k in wide]),'all_daily_values.csv':csv_data(rows,wide),'function_results.csv':csv_data(fun,FUNCTION_COLUMNS),'variable_dictionary.csv':csv_data(units),'actual_daily_drivers.csv':csv_data(source_rows,['day','revision','key','label','unit','value']),'module_snapshot.csv':csv_data(module_rows,['day','revision','sequence','node_id','node_title','direction','key','label','unit','value']),'current_observation.json':json_bytes(frozen['observation']),'model_catalog.json':json_bytes(catalogue),'case.json':json_bytes(frozen['case']),'spatial_daily_results.csv':csv_data(spatial_history,list(dict.fromkeys(k for r in spatial_history for k in r)) or ['day']),'spatial_units.csv':csv_data(spatial_units(list(dict.fromkeys(k for r in spatial_history for k in r))),['key','unit','scope']),'spatial_cells.csv':csv_data(cells,CELL_COLUMNS),'spatial_fluxes.csv':csv_data(faces,FACE_COLUMNS),'spatial_result.json':json_bytes(spatial_json)}
    sub=frozen['observation'].get('subdaily')
    if sub:
        files['latest_subdaily.json']=json_bytes(sub)
        files['latest_subdaily_functions.csv']=csv_data(sub['history'])
        files['latest_leach_field_profile.csv']=csv_data(sub.get('profile') or [],['day','substep','time_day','dt_day','third_water_l','third_n_g','third_tn','end_pool_tn','field_water_l','field_n_g','field_cod_g','field_tn','application_fraction'])

    meta['files_sha256']={name:hashlib.sha256(raw).hexdigest() for name,raw in files.items()};files['manifest.json']=json_bytes(meta)
    return files,meta


def register(app,get_session,get_spatial,language='zh'):
    from fastapi.responses import JSONResponse,Response
    cache={};lock=threading.Lock()
    @app.post('/api/results/prepare')
    def prepare(body:dict):
        frozen=capture(get_session(),get_spatial(),language);key=secrets.token_urlsafe(24)
        with lock:
            now=time.monotonic()
            for old in list(cache):
                if now-cache[old][0]>600:cache.pop(old)
            while len(cache)>=2:cache.pop(next(iter(cache)))
            cache[key]=(now,frozen)
        return dict(export_id=key,**frozen['metadata'],expires_in_seconds=600)
    @app.get('/api/results/download')
    def download(export_id:str,format:str='zip',start:int=1,end:int|None=None):
        if format not in ('zip','json','daily','functions','spatial_cells','spatial_daily'):raise ModelError('Unsupported export format')
        with lock:
            saved=cache.get(export_id)
            if not saved or time.monotonic()-saved[0]>600:raise ModelError('Export capture expired; refresh the export dialog')
            frozen=saved[1]
        files,meta=build_files(frozen,start,frozen['metadata']['completed_days'] if end is None else end)
        if format=='zip':
            out=io.BytesIO()
            with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
                for name,raw in files.items():z.writestr(name,raw)
            raw=out.getvalue();suffix='zip';mime='application/zip'
        elif format=='json':
            rows=[r for r in frozen['case']['trajectory']['history'] if start<=r['day']<=meta['selected_end']]
            spatial_daily=[r for r in frozen['spatial']['history'] if start<=r['day']<=meta['selected_end']] if frozen['spatial'] else []
            raw=json_bytes(dict(manifest=meta,case=frozen['case'],daily_results=rows,variable_dictionary=dictionary(frozen),observation=frozen['observation'],spatial=json.loads(files['spatial_result.json']),spatial_daily=spatial_daily))
            suffix='json';mime='application/json'
        else:
            name={'daily':'all_daily_values.csv','functions':'function_results.csv','spatial_cells':'spatial_cells.csv','spatial_daily':'spatial_daily_results.csv'}[format]
            raw=files[name];suffix='csv';mime='text/csv; charset=utf-8'
        return Response(raw,media_type=mime,headers={'Content-Disposition':f'attachment; filename=nitrogen-results-r{meta["revision"]}-{start}-{meta["selected_end"]}-{format}.{suffix}'})
