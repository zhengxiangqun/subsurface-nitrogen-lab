import {useRef,useState} from 'react';
import type {Field} from './types';
import {driverTableCSV,requiredDriver,resizeDriverRows} from './driver_entries';
import './drivers.css';
type Props={fields:Field[];totalDays:number;language:'zh'|'en';onClose:()=>void;onPreview:(file:File)=>Promise<void>;onMode:(mode:string)=>void};
export default function DriverEntry({fields,totalDays,language,onClose,onPreview,onMode}:Props){
  const zh=language==='zh',t=(z:string,e:string)=>zh?z:e;
  const [view,setView]=useState<'file'|'table'>('table'),[rows,setRows]=useState<Record<string,string>[]>(()=>resizeDriverRows([],7)),[start,setStart]=useState(1),[mode,setMode]=useState('replace'),[page,setPage]=useState(0),[working,setWorking]=useState(false),[error,setError]=useState('');
  const [defaults,setDefaults]=useState(()=>new Set(fields.filter(f=>f.key!=='day'&&!f.derived&&!requiredDriver(f.key,f)&&f.default!==null).map(f=>f.key)));
  const fileRef=useRef<HTMLInputElement>(null),pages=Math.ceil(rows.length/25),visible=rows.slice(page*25,page*25+25);
  const count=(n:number)=>{if(Number.isInteger(n)&&n>=1&&n<=3660){setRows(old=>resizeDriverRows(old,n));setPage(p=>Math.min(p,Math.ceil(n/25)-1));setError('');}};
  const chooseMode=(m:string)=>{setMode(m);setStart(m==='append'?totalDays+1:1);setError('');};
  const preview=async(file:File)=>{setWorking(true);setError('');try{onMode(mode);await onPreview(file);}catch(e){setError(String(e instanceof Error?e.message:e));}finally{setWorking(false);}};
  const csv=()=>driverTableCSV(fields,rows,start,defaults);
  const download=()=>{try{const text=csv(),url=URL.createObjectURL(new Blob([text],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download='nitrogen-entered-drivers.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),0);setError('');}catch(e){setError(String(e instanceof Error?e.message:e));}};
  const submit=()=>{try{void preview(new File([csv()],'nitrogen-entered-drivers.csv',{type:'text/csv'}));}catch(e){setError(String(e instanceof Error?e.message:e));}};
  const example=()=>{setRows(Array.from({length:7},(_,i)=>Object.fromEntries(fields.filter(f=>f.key!=='day').map(f=>[f.key,String(({q_l_d:400,tn_mg_l:60,cod_mg_l:400,temperature_c:[12,13,15,14,16,17,15][i],rain_mm:[0,0,6,0,12,0,0][i],pet_mm:3,solar_mj_m2_d:15,extra_water_l_d:0} as Record<string,number>)[f.key]??f.default??'')]))));setDefaults(new Set());setStart(1);setMode('replace');setPage(0);setError('');};
  return <div className="modal-backdrop"><section className="modal wide driver-entry" role="dialog" aria-modal="true" aria-label={t('驱动数据填表与导入','Driver data entry and import')}>
    <div className="section-title"><h2>{t('驱动数据 · 填表或导入','Driver data · enter or import')}</h2><button onClick={onClose}>{t('关闭','Close')}</button></div>
    <p>{t('每天一行，填写原污水及天气输入。原污水流量和总氮必须填写。表内所有字段均按当前模型声明的单位读取。','One row per day, for raw wastewater and weather. Raw flow and total N are required. Units follow the active model.')}</p>
    <details className="driver-template-panel"><summary>{t('下载填写模板 / 示例 / 当前数据','Download templates / example / current data')}</summary><div className="row-buttons driver-downloads">
      <a href="/api/data/template.xlsx" download>{t('下载Excel填写模板（365天）','Excel entry template (365 days)')}</a>
      <a href="/api/data/template.csv?kind=blank&days=365" download>{t('下载空白CSV（365天）','Blank CSV (365 days)')}</a>
      <a href="/api/data/template.csv?kind=example&days=7" download>{t('下载7天导入示例（非实测）','7-day import example (synthetic)')}</a>
      <a href="/api/data/current.csv" download>{t('导出当前驱动数据','Export current drivers')}</a>
    </div></details>
    <div className="row-buttons" role="tablist" aria-label={t('数据准备方式','Data preparation method')}>
      <button role="tab" aria-selected={view==='table'} onClick={()=>setView('table')}>{t('在线填表','Enter a table')}</button>
      <button role="tab" aria-selected={view==='file'} onClick={()=>setView('file')}>{t('文件导入','Import a file')}</button>
    </div>
    {error&&<p role="alert" className="driver-error">{error}</p>}
    {view==='file'?<div className="driver-file-panel">
      <p>{t('支持CSV、UTF-8/GB18030文本和xlsx，文件不超过5 MB、最多3660行数据。首行为表头；不要插入单位行、合计行或合并单元格。Excel模板中的“驱动数据（导入）”工作表会被优先读取。','Supports CSV, UTF-8/GB18030 text and XLSX, up to 5 MB and 3660 records. Use one header row; no extra unit/total rows or merged cells. The template data sheet is read before the active sheet.')}</p>
      <input ref={fileRef} type="file" accept=".csv,.txt,.xlsx" aria-label={t('选择驱动数据文件','Select driver data file')} onChange={e=>{const f=e.target.files?.[0];if(f)void preview(f);e.target.value='';}}/>
      <p>{t('选择文件后先预览，核对字段映射、倍率、偏移和默认值；点击“验证并导入”才替换或追加主数据。选择空白模板不会自动填补数值。','A file opens in mapping preview first. Review columns, scaling, offsets and defaults before applying it. Blank mapped cells are rejected.')}</p>
    </div>:<>
      <div className="driver-controls">
        <label>{t('导入方式','Import mode')}<select aria-label={t('填表导入方式','Table import mode')} value={mode} onChange={e=>chooseMode(e.target.value)}><option value="replace">{t('替换，从第1天开始','Replace, from day 1')}</option><option value="append" disabled={totalDays>=3660}>{t(`追加，现有${totalDays}天`,`Append after ${totalDays} days`)}</option></select></label>
        <label>{t('起始日序','Starting day')}<input type="number" min="1" max="3660" aria-label={t('填表起始日序','Table starting day')} value={start} onChange={e=>setStart(Number(e.target.value))}/></label>
        <label>{t('填写天数','Number of days')}<input type="number" min="1" max="3660" aria-label={t('填表天数','Table number of days')} value={rows.length} onChange={e=>count(Number(e.target.value))}/></label>
      </div>
      <p id="driver-grid-help" className="driver-grid-help">{t('在下表直接填写流量和总氮（*必填）；可左右滚动查看其他列。灰色列采用默认值，可在表格下方取消默认后填写。','Enter flow and total N directly below (*required). Scroll sideways for other columns. Gray columns use defaults; uncheck defaults below to edit them.')}</p>
      <div className="row-buttons"><button onClick={example}>{t('用7天示例填表（非实测）','Fill a synthetic 7-day example')}</button><button disabled={rows.length>=3660} onClick={()=>{setRows(old=>[...old,{}]);setPage(Math.floor(rows.length/25));}}>{t('新增空白一天','Add a blank day')}</button><button disabled={rows.length>=3660} onClick={()=>{setRows(old=>[...old,{...old.at(-1)}]);setPage(Math.floor(rows.length/25));}}>{t('复制末行新增一天','Copy the last day')}</button></div>
      <div className="driver-grid" role="region" aria-label={t('逐日驱动数据填写表格','Daily driver entry grid')} aria-describedby="driver-grid-help" tabIndex={0}><table><thead><tr>{fields.map(f=><th key={f.key}>{f.label}{requiredDriver(f.key,f)?' *':''}<small>{f.unit}</small><code>{f.key}</code></th>)}</tr></thead><tbody>{visible.map((row,j)=>{const i=page*25+j,day=start+i;return <tr key={i}>{fields.map(f=><td key={f.key}>{f.key==='day'?day:f.derived?<span>{t('由分流计算','Calculated from streams')}</span>:<input type="number" step="any" min={f.min} max={f.max} disabled={defaults.has(f.key)} aria-label={`${f.label} · ${t('第','Day ')}${day}${t('天','')}`} value={defaults.has(f.key)?f.default??'':row[f.key]??''} onChange={e=>setRows(old=>old.map((r,k)=>k===i?{...r,[f.key]:e.target.value}:r))}/>}</td>)}</tr>;})}</tbody></table></div>
      <div className="row-buttons"><button disabled={page===0} onClick={()=>setPage(p=>p-1)}>{t('上一页','Previous')}</button><span>{t(`第${page+1}/${pages}页，共${rows.length}天`,`Page ${page+1}/${pages}, ${rows.length} days`)}</span><button disabled={page+1>=pages} onClick={()=>setPage(p=>p+1)}>{t('下一页','Next')}</button></div>
      <details><summary>{t('可选项默认值（勾选表示明确采用默认）','Optional defaults (checked values are used explicitly)')}</summary><div className="driver-defaults">{fields.filter(f=>f.key!=='day'&&!f.derived&&!requiredDriver(f.key,f)&&f.default!==null).map(f=><label key={f.key}><input type="checkbox" checked={defaults.has(f.key)} onChange={e=>setDefaults(old=>{const next=new Set(old);if(e.target.checked)next.add(f.key);else next.delete(f.key);return next;})}/>{f.label} = {f.default} {f.unit}</label>)}</div></details>
      <p className="driver-weather-note">{t('默认温度20℃表示恒温，不能代表当地四季。全年研究请取消天气默认勾选并填入逐日数据。日序第1天的实际日期在“植物与种植日历”设置；本表不自动改动种植计划。','Default 20 C is constant temperature. For annual studies, uncheck weather defaults and enter daily observations. Set the date of day 1 in the cultivation calendar; this table does not change planting schedules.')}</p>
      <p>{t('0是有效输入，空白不会转成0。勾选默认的列不写入CSV，下一步会列出采用的默认值。预览不会替换主数据。','Zero is valid; blanks never become zero. Checked default columns are omitted from CSV and listed in the next preview. Preview does not replace main drivers.')}</p>
      <div className="row-buttons"><button disabled={working} onClick={download}>{t('导出已填CSV','Export entered CSV')}</button><button className="primary" disabled={working} onClick={submit}>{working?t('正在校验…','Checking…'):t('校验并预览列映射','Validate and preview mapping')}</button></div>
    </>}
    <details><summary>{t('填写规则与字段说明','Entry rules and field definitions')}</summary><p>{t('TN以氮计mg N/L；流量为每日总升数L/d（m³/d需乘1000）；辐射是MJ/(m²·d)。土壤参数、库存和种植日期请在模型中修改。新增驱动字段先声明并接入函数；CSV模板会随当前字段更新，Excel模板为基础9项。','TN is mg N/L; flow is L/day (multiply m³/day by 1000); radiation is MJ/(m²·day). Edit soil, inventories and planting dates in their panels. Declare and connect custom drivers before importing them. CSV reflects current fields; Excel contains the nine base fields.')}</p><table><thead><tr><th>{t('输入项','Input')}</th><th>{t('代码与单位','Code / unit')}</th><th>{t('合法范围','Valid range')}</th></tr></thead><tbody>{fields.map(f=><tr key={f.key}><td>{f.label}</td><td><code>{f.key}</code> · {f.unit}</td><td>{f.min}–{f.max}</td></tr>)}</tbody></table></details>
  </section></div>;
}
