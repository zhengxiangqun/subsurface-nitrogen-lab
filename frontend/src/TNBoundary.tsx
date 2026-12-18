import {tnBoundary} from './tn_boundary';
import type {Definition,Snapshot} from './types';
import {number} from './Graph';
export default function TNBoundary({definition:d,snapshot:s,language}:{definition:Definition;snapshot:Snapshot;language:'zh'|'en'}){
 const zh=language==='zh',t=(z:string,e:string)=>zh?z:e;
 if(!d.septic)return null;
 const r=tnBoundary(s.history,d.parameters.p_area.value);
 return <section aria-label={t('第三格至LEACH FIELD同日浓度核对','Same-day chamber 3 and leach-field TN')} style={{padding:'16px 22px',borderBottom:'1px solid #365469'}}>
  <h3>{t('第三格出水 → LEACH FIELD：同日核对','Chamber 3 effluent → leach field: same-day comparison')}</h3>
  {!r?<p>{t('等待第一个完整日提交；不以暂存值比较日末库存。','Waiting for the first committed day.')}</p>:<>
   <p>{t(`以下均为第${r.day}天已提交结果。`,`All readings are committed day ${r.day}.`)}{s.current_day>r.day&&s.node_index>0?t('当日部分模块尚未提交。','The current partial day is not yet committed.'):''}</p>
   <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(170px,1fr))',gap:12}}>
    {[[t('第三格池内TN（日末）','Chamber 3 liquid TN (end)'),r.pool],[t('第三格全天流量加权出水TN','Chamber 3 daily flow-weighted effluent TN'),r.outlet],[t('实际LEACH FIELD布水TN','Actual leach-field TN'),r.field]].map(([label,v])=><article key={String(label)}><strong>{label}</strong><p>{v===null?t('无水流，浓度未定义','No flow; concentration undefined'):`${number(v as number)} mg N/L`}</p></article>)}
   </div><p>{t('实际布水','Applied water')}: {number(r.water)} L/d · {t('实际入土总氮','Applied total N')}: {number(r.n)} g N/d</p>
  </>}
  <p>{t('无补水、无下游反应时，第三格出水与有水流的布水支路浓度相同；无氮补水只会稀释。限量或按需分流改变水量和氮质量。','Without supplemental water or downstream reaction, third-chamber effluent and a flowing application branch have the same concentration. Nitrogen-free water dilutes; proportional allocation changes water and mass.')}</p>
  {d.septic.subdaily&&<p>{t('日末池内TN也是该时刻充分混合池的瞬时出水TN；全天出水浓度按全日出水质量/全日水量计算，启动和变工况时两者可以不同。','End-of-day mixed-pool TN equals instantaneous outlet TN at that time. Daily effluent TN is daily mass divided by daily water; it may differ during startup or changing conditions.')}</p>}
  {!['implicit_mixed_outflow_v2','continuous_subdaily_v3'].includes(d.septic.exchange_scheme||'')&&<p role="status">{t('此旧案例仍采用脉冲排水算法，池内与出水TN存在数值口径偏差。可在“三格化粪池与灰水接入”显式升级并重算，原结果保留为基线。','This archived case still uses pulse exchange with inconsistent pool/outflow timing. Upgrade explicitly in the septic panel; retain the original baseline.')}</p>}
 </section>;
}
