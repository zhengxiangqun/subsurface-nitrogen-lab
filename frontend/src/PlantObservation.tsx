import type {Definition, Snapshot} from './types';
import {dayDate} from './plant_calendar';
import {plantSeries,uptakeStatus} from './plant_observation';
import {number} from './Graph';
import './plant-observation.css';

export default function PlantObservation({definition:d,snapshot:s,language,onCalendar,onProcess}:{definition:Definition;snapshot:Snapshot;language:'zh'|'en';onCalendar:()=>void;onProcess:(id:string)=>void}) {
  const m=d.plant_management;
  if(!m) return null;
  const t=(zh:string,en:string)=>language==='zh'?zh:en;
  const label=(day:number)=>t(`第${day}天`,`day ${day}`)+` (${dayDate(m.origin_date,day)})`;
  const period=(a:number,b:number)=>a===b?label(a):`${label(a)} — ${label(b)}`;
  const status=(code:string)=>({
    bare:t('无保留植株，根深与需氮均为0（空地期）','No standing plant; root depth and N demand are zero (bare period)'),
    dormant:t('日历不在生长期，保留植株（休眠/季外）','Outside the active calendar period, with standing plants retained'),
    inactive:t('生长开关为0（请核对成熟积温与季节开关）','Growth switch is zero; check thermal maturity and seasonal switch'),
    cold:t('温度生长倍率为0','Temperature growth multiplier is zero'),
    dry:t('水分生长倍率为0','Water growth multiplier is zero'),
    'no-demand':t('当日需氮为0，请查看辐射、冠层和需氮函数','Daily N demand is zero; inspect radiation, canopy and demand functions'),
    'no-supply':t('根区可达供氮为0','Accessible root-zone N supply is zero'),
    uptake:t('当日实际吸氮大于0','Actual daily N uptake is positive'),
    custom:t('请核对实际吸氮函数及输入，未按预设推断原因','Inspect the actual uptake expression and inputs; no preset cause inferred'),
    unknown:t('没有可用的吸氮结果','No available uptake result'),
  }[code] || code);
  const uptake=plantSeries(s.history,'crop_uptake'),stock=plantSeries(s.history,'plant_n_new');
  const last=s.history.at(-1);
  return <section className="plant-observation" aria-label={t('种植与吸氮计算说明','Planting and N uptake observations')}>
    <div className="section-title"><h3>{t('种植日期与吸氮起点','Planting dates and uptake onset')}</h3><button onClick={onCalendar}>{t('修改种植日期 / 植物种类','Edit planting dates / species')}</button></div>
    <p>{t('当前已应用日历（并非所有作物都从第1天种植）：','Currently applied calendar (planting may start after day 1): ')}</p>
    <ul>{m.rows.map(row=><li key={row.id}>{row.name}：{period(d.parameters[row.parameters.start_day].value,d.parameters[row.parameters.end_day].value)}</li>)}</ul>
    <p>{t('初始植株氮','Initial plant N')}: {number(d.states.st_plant_n?.value)} g N · {t('初始植株编号','Initial plant slot')}: {d.states.st_plant_slot?.value ?? '—'}</p>
    <p>{t('已提交历史中的吸氮','Uptake in committed history')}: {uptake.initialZeroEnd>0?t(`${period(1,uptake.initialZeroEnd)}为0。`,`${period(1,uptake.initialZeroEnd)} is zero. `):''}{uptake.firstPositive!==undefined?t(`首次大于0：${label(uptake.firstPositive)}。`,`First positive: ${label(uptake.firstPositive)}. `):t('已计算日内尚无正吸氮值。','No positive uptake in calculated days yet.')}</p>
    {uptake.groups.map(g=><p className="plant-zero-reason" key={g.start}>{period(g.start,g.end)}：{status(g.status)}</p>)}
    <p>{t('植株氮库存','Plant N inventory')}: {stock.initialZeroEnd>0?t(`${period(1,stock.initialZeroEnd)}为0。`,`${period(1,stock.initialZeroEnd)} is zero. `):''}{stock.firstPositive!==undefined?t(`首次大于0：${label(stock.firstPositive)}。`,`First positive: ${label(stock.firstPositive)}. `):t('已计算日内尚无正库存值。','No positive inventory in calculated days yet.')}</p>
    <p className="muted">{t('以上起点按各日实际结果读取；未计算日不当作0。日期修改后需应用并重算，历史值才会改变。','Onsets use actual daily results; uncalculated days are not zeros. Apply the edited calendar and recalculate to change historical results.')}</p>
    {last&&<details><summary>{t('最后已提交日','Last committed day')} · {label(last.day)} · {t('修订','revision')} {last.revision}：{status(uptakeStatus(last))}</summary><table><thead><tr><th>{t('实际计算中间量','Computed intermediate')}</th><th>{t('数值','Value')}</th></tr></thead><tbody>{[
      ['calendar_slot',t('日历生长期编号','Active calendar slot'),'1'],['plant_slot',t('保留植株编号','Standing plant slot'),'1'],['root_growing',t('当日根深','Root depth'),'m'],['season_activity',t('生长开关','Growth switch'),'1'],['temperature_activity',t('温度倍率','Temperature multiplier'),'1'],['water_stress',t('水分倍率','Water multiplier'),'1'],['n_demand',t('需氮','N demand'),'g N'],['n_supply',t('可达供氮','Accessible N supply'),'g N'],['crop_uptake',t('实际吸氮','Actual uptake'),'g N'],['plant_n_new',t('收获后植株氮','Plant N after harvest'),'g N'],['harvest_export_n',t('收获移出氮','Harvest N export'),'g N']
    ].map(([key,name,unit])=><tr key={key}><td>{name} <code>{key}</code></td><td>{number(last[key])} {unit}</td></tr>)}</tbody></table></details>}
    <p>{t('吸氮取自土壤矿质氮池，含初始土壤氮和进水转化的氮；当前未按来源示踪。植株库存还受移栽、周转和收获影响。','Uptake draws from soil mineral N, including initial soil N and transformed influent N; source attribution is not tracked. Plant inventory also reflects transplant input, turnover and harvest.')}</p>
    <div className="row-buttons"><button onClick={()=>onProcess('plant_calendar')}>{t('查看日历函数与接线','Inspect calendar function and wiring')}</button><button onClick={()=>onProcess('crop_uptake')}>{t('查看吸氮函数与输入','Inspect uptake function and inputs')}</button></div>
    {s.current_day>s.completed&&s.node_index>0&&<p>{t('当前日尚在逐模块计算，上述诊断截至最后已提交日；曲线可同时显示带日序的暂存点。','A day is being stepped; diagnostics end at the last committed day. Curves may also show a dated provisional point.')}</p>}
  </section>;
}
