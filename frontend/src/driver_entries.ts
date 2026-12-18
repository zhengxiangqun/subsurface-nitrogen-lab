import type {Field} from './types';
export const requiredDriver=(key:string,field?:Field)=>field?.required??(!field?.derived&&(key==='q_l_d'||key==='tn_mg_l'));
export function resizeDriverRows(rows:Record<string,string>[],count:number){
  return Array.from({length:count},(_,i)=>({...rows[i]}));
}
export function driverTableCSV(fields:Field[],rows:Record<string,string>[],start:number,defaults:Set<string>){
  if(!Number.isInteger(start)||start<1||!rows.length||start+rows.length-1>3660)throw Error('Day indices must be consecutive within 1–3660 / 日序须在1–3660内连续');
  const columns=fields.filter(f=>!f.derived&&(f.key==='day'||requiredDriver(f.key,f)||!defaults.has(f.key)));
  const quote=(v:string|number)=>'"'+String(v).replaceAll('"','""')+'"';
  const data=rows.map((row,i)=>columns.map(f=>{
    if(f.key==='day')return start+i;
    const raw=row[f.key]?.trim();
    if(!raw)throw Error(`Day ${start+i} / 第${start+i}天：${f.label} (${f.unit}) 未填写 / missing`);
    const value=Number(raw);
    if(!Number.isFinite(value)||value<f.min||value>f.max)throw Error(`Day ${start+i} / 第${start+i}天：${f.label} must be / 须在 ${f.min}–${f.max} ${f.unit}`);
    return value;
  }));
  return '\ufeff'+[columns.map(f=>f.key),...data].map(row=>row.map(quote).join(',')).join('\r\n')+'\r\n';
}
