import {useState} from 'react';
import type {Definition,Snapshot} from './types';
export default function SubdailyMonitor({definition:d,snapshot:s,language,node}:{definition:Definition;snapshot:Snapshot;language:'zh'|'en';node?:string}){
 const [chosen,setChosen]=useState('tank_tn_3');const t=(z:string,e:string)=>language==='zh'?z:e;
 if(!d.septic?.subdaily)return null;
 const nodes=d.nodes.filter(n=>n.time_domain==='septic_substep'&&(!node||n.id===node));const outputs=Object.assign({},...nodes.map(n=>n.outputs));const keys=Object.keys(outputs);if(!keys.length)return null;
 const key=keys.includes(chosen)?chosen:keys[0],meta=outputs[key],sub=s.subdaily,rows=sub?.history||[],latest=rows.at(-1);const max=Math.max(1e-12,...rows.map(r=>Math.abs(r[key]||0)));
 return <section className="subdaily-monitor" style={{padding:12,border:'1px solid #365469',margin:'12px 0'}}><h3>{t('三格子日步 · 实际函数计算','Tank substeps · actual function calculation')}</h3>
 <p>{sub?t(`第${sub.day}天 · 已完成子步 ${sub.completed_substeps}/${sub.total_substeps}`,`Day ${sub.day} · completed substeps ${sub.completed_substeps}/${sub.total_substeps}`):t('尚未计算子步','No substep calculated')}{t('；主状态仍在整日守恒通过后提交。','; main state commits after daily conservation checks.')}</p>
 <label>{t('子日步曲线变量','Subdaily curve variable')}<select aria-label="Subdaily curve variable" value={key} onChange={e=>setChosen(e.target.value)}>{keys.map(k=><option key={k} value={k}>{outputs[k].label} · {k}</option>)}</select></label>
 <p>{meta.label}: {latest?.[key]?.toPrecision(7)??'—'} {meta.unit} · {meta.aggregation==='sum'?t('每子步积分量；日末求和','Step-integrated transfer; sum over day'):t('子步末值；日末取最后值','Step-end value; last value per day')}</p>
 <svg viewBox="0 0 300 90" role="img" aria-label={t('实际子日步动态曲线','Actual subdaily dynamic curve')}><path d={rows.map((r,i)=>`${i?'L':'M'}${i*300/Math.max(1,rows.length-1)} ${82-(r[key]||0)/max*75}`).join(' ')} fill="none" stroke="#78e1bd" strokeWidth="2"/></svg>
 <p>{t('仅显示当前/最近计算日的真实子步；可用工具栏单步、暂停和结果导出。土壤、作物与供水控制仍读取全日积分边界。','Only the current/latest actual day is retained. Toolbar stepping, pause and result exports apply. Soil, crop and allocation control read daily integrated boundaries.')}</p></section>;
}
