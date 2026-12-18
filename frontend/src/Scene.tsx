import {dailyObservation} from './observations';
import TNBoundary from './TNBoundary';
import {pretreatmentStatus} from './pretreatment_status';
import type { Definition, Graph, Snapshot } from './types';
import type { KeyboardEvent } from 'react';
import { number, colors } from './Graph';
import PlantObservation from './PlantObservation';
import {showStandingPlant} from './plant_observation';
import {nitrogenFates} from './nitrogen_fates';
import './nitrogen-fates.css';

type Props = {
  definition: Definition;
  graph: Graph;
  snapshot: Snapshot;
  onModel: (id: string) => void;
  onProcess: (id: string) => void;
  onScenario: (load: number) => void;
  onDesign: () => void;
  onPlants: () => void;
};

function SmallCurve({
  snapshot: s,
  graph,
  variable,
  label,
  flowVariable,
  committedOnly=false,
}: {
  snapshot: Snapshot;
  graph: Graph;
  variable: string;
  label: string;
  flowVariable?:string;
  committedOnly?:boolean;
}) {
  committedOnly=committedOnly||!!graph.variables[variable]?.aggregation;
  const trace = s.trace[graph.producers[variable]],
    rows = s.history.map((r) => ({ day: r.day, v: flowVariable&&!(r[flowVariable]>0)?NaN:r[variable] }));
  if (!committedOnly && trace && trace.day > (rows.at(-1)?.day || 0))
    rows.push({ day: trace.day, v: trace.outputs[variable] });
  const values = rows, finiteValues=rows.filter(r=>Number.isFinite(r.v)),
    low = Math.min(0, ...finiteValues.map((r) => r.v)),
    high = Math.max(low + 1e-9, ...finiteValues.map((r) => r.v)),
    color = colors[graph.variables[variable].kind || 'nitrogen'];
  const latest=committedOnly?s.history.at(-1):null;
  const noFlow=!!(flowVariable&&latest&&!(latest[flowVariable]>0));
  const displayValue=committedOnly?latest?.[variable]:trace?.outputs[variable];
  const displayDay=committedOnly?latest?.day:trace?.day;
  return (
    <div className="scene-curve">
      <h3>{label}</h3>
      <p>
        {noFlow?'No application':number(displayValue)}{' '}
        <small>
          {graph.variables[variable].unit} · Day {displayDay ?? '—'}{!committedOnly&&trace&&trace.day>(s.history.at(-1)?.day||0)?' · provisional':''}
        </small>
      </p>
      <svg viewBox="0 0 300 95" role="img" aria-label={`${label} computed curve synchronized with the circuit`}>
        <path d="M26 10V70H286" stroke="#507080" fill="none" />
        <path
          d={values
            .map(
              (r, i) =>
                !Number.isFinite(r.v)?'':`${i&&Number.isFinite(values[i-1]?.v) ? 'L' : 'M'}${26 + ((r.day - 1) / Math.max(1, s.total - 1)) * 260} ${70 - ((r.v - low) / (high - low)) * 53}`,
            )
            .join(' ')}
          fill="none"
          stroke={color}
          strokeWidth="2.4"
        />
        <text x="26" y="88" fill="#a9c5d4" fontSize="10">
          Day 1
        </text>
        <text x="286" y="88" textAnchor="end" fill="#a9c5d4" fontSize="10">
          Day {s.total}
        </text>
      </svg>
    </div>
  );
}

export default function Scene({
  definition: d,
  graph: g,
  snapshot: s,
  onModel,
  onProcess,
  onScenario,
  onDesign,
  onPlants,
}: Props) {
  const p = (key: string) => d.septic && /^v[123]$/.test(key) ? d.parameters.p_septic_volume.value * [2,1,3][Number(key[1])-1]/6 : d.parameters['p_' + key].value;
  const val = (key: string) => dailyObservation(g,s,key).value;
  const driver = s.values.day ? s.values : s.driver;
  const q = d.water_management ? (val('soil_water_mm') ?? 0)*p('area') : (driver.q_l_d || 0) + (driver.extra_water_l_d || 0),
    load = q / p('area');
  const cumInput = s.state.st_cum_input;
  const managed=!!d.plant_management;
  const fates=nitrogenFates(d.mass_states,s.state,managed);
  const nParts = [
    [managed?'Other system inventory (excluding plants)':'System inventory', fates.otherInventory, '#bea2f2'],
    [managed?'Standing plant N + cumulative harvest export':'Crop uptake', fates.cropDestination, colors.crop],
    [' Gaseous Losses ', s.state.st_cum_gas, colors.gas],
    [' Deep Leaching ', s.state.st_cum_leach, colors.nitrogen],
    ['N requiring another destination', fates.diverted, '#9eabb5'],
  ] as const;
  const nTotal = nParts.reduce((total, item) => total + item[1], 0);
  const rootRatio = Math.min(1, s.state.st_root_depth / p('soil_depth'));
  const biomassScale = 0.35 + Math.min(0.65, Math.log1p(s.state.st_biomass / p('area')) / 6);
  const activeModel = d.nodes.find((n) => n.id === s.last_node)?.model;
  const click = (id: string) => ({
    role: 'button' as const,
    tabIndex: 0,
    onClick: (e: { stopPropagation: () => void }) => {
      e.stopPropagation();
      onProcess(id);
    },
    onKeyDown: (e: KeyboardEvent<SVGGElement>) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        e.stopPropagation();
        onProcess(id);
      }
    },
  });
  const pretreatment=pretreatmentStatus(s.state,val('black_q'),val('black_n'),driver.q_l_d);
  if(d.septic)pretreatment.bypassed=false;
  const tank = (i: number) => {
    const n = s.state[`st_tank${i}_org`] + s.state[`st_tank${i}_nh`] + (s.state[`st_tank${i}_no`]||0);
    return (n / p('v' + i)) * 1000;
  };
  return (
    <div className={`physical-scene ${s.running ? 'is-running' : 'is-paused'}`}>
      <div className="scene-heading">
        <div>
          <h2> Domestic wastewater treatment process  ·  Intuitive dynamic simulation </h2>
          <p>
             Shares the same computational session with circuit design  ·  Revision  {s.revision} · {s.completed} days submitted 
          </p>
        </div>
        <div className="row-buttons">
          <button onClick={() => onScenario(10)}>A · 10 L/(m²·d)</button>
          <button onClick={() => onScenario(20)}>B · 20 L/(m²·d)</button>
          <button onClick={onDesign}> View circuit diagram of the same model </button>
        </div>
      </div>
      <div className="scene-kpis">
        <div>
          <small> Current daily nitrogen input from raw wastewater </small>
          <strong>
            {number(val('feed_n'))} <i>g N/d</i>
          </strong>
        </div>
        <div>
          <small> Current distribution load </small>
          <strong>
            {number(load)} <i>L/(m²·d)</i>
          </strong>
        </div>
        <div>
          <small>{managed?'Cumulative uptake (internal transfer)':'Cumulative crop nitrogen uptake'}</small>
          <strong>
            {number(s.state.st_cum_crop)} <i>g N</i>
          </strong>
        </div>
        <div>
          <small> Cumulative inflow nitrogen  /  Completed Day </small>
          <strong>
            {number(cumInput)} <i>g N</i>
          </strong>
        </div>
      </div>
      <TNBoundary definition={d} snapshot={s} language="en"/>
      {pretreatment.bypassed&&<p role="status" style={{padding:"12px 22px",background:"#28434c"}}>All influent bypasses the three tanks; their zero TN is a real zero inventory. The scene does not apply an additional pretreatment.</p>}<div className="scene-svg-scroll">
        <svg
          className="garden-scene"
          viewBox="0 0 1280 650"
          role="img"
          aria-label=" Raw wastewater black-gray separation, three-chamber pretreatment, subsurface distribution, soil nitrogen transformation, crop uptake, and deep leaching; all readings from current computational kernel "
        >
          <defs>
            <linearGradient id="sceneSky" x2="0" y2="1">
              <stop stopColor="#cde9ef" />
              <stop offset="1" stopColor="#f0f4df" />
            </linearGradient>
            <linearGradient id="sceneSoil" x2="0" y2="1">
              <stop stopColor="#80654a" />
              <stop offset="1" stopColor="#47392f" />
            </linearGradient>
            <pattern id="soilTexture" width="35" height="25" patternUnits="userSpaceOnUse">
              <path d="M8 7h4M24 18h2" stroke="#e8c89b" opacity=".2" strokeWidth="2" />
            </pattern>
            <g id="scenePlant">
              <path d="M0 0Q-5 -52 2 -112" fill="none" stroke="#407b4d" strokeWidth="5" />
              <path
                d="M0 -20Q-44 -23 -45 -65Q-10 -59 0 -20M0 -53Q17 -90 51 -89Q43 -52 0 -53"
                fill="#42985f"
              />
              <path
                d="M0 -73Q-35 -84 -29 -119Q0 -112 0 -73M0 -13Q19 -45 40 -32Q28 -7 0 -13"
                fill="#80ad4f"
              />
            </g>
          </defs>
          <rect width="1280" height="270" fill="url(#sceneSky)" />
          <circle cx="1190" cy="68" r="30" fill="#f7d389" />
          <path d="M0 203Q180 119 370 207T790 188T1280 182V280H0" fill="#bad3b5" />
          <path d="M0 244Q130 192 330 238T860 235T1280 222V286H0" fill="#91b68b" />
          <rect y="280" width="1280" height="370" fill="url(#sceneSoil)" />
          <rect y="280" width="1280" height="370" fill="url(#soilTexture)" />
          <path d="M0 280H1280" stroke="#78a257" strokeWidth="12" />
          <g aria-label=" Raw wastewater input ">
            <path d="M28 155L105 92L182 155" fill="#bb7660" stroke="#86604d" strokeWidth="3" />
            <rect
              x="44"
              y="153"
              width="126"
              height="119"
              rx="2"
              fill="#f4e7c8"
              stroke="#a5977c"
              strokeWidth="2"
            />
            <rect x="91" y="216" width="36" height="56" fill="#937860" />
            <rect x="59" y="172" width="34" height="29" fill="#b2d2d9" stroke="#9b8d72" />
            <rect x="120" y="172" width="34" height="29" fill="#b2d2d9" stroke="#9b8d72" />
            <text x="106" y="72" textAnchor="middle" className="scene-dark-label">
               {pretreatment.bypassed?'Influent (bypass)':'Domestic wastewater'}
            </text>
            <text x="106" y="88" textAnchor="middle" className="scene-dark-small">
              {number(driver.q_l_d)} L/d · TN {number(driver.tn_mg_l)} mg/L
            </text>
          </g>
          <g {...click('source')} aria-label=" View blackwater-greywater diversion module principles ">
            <rect x="170" y="178" width="455" height="150" fill="transparent" pointerEvents="all" />
            <path d="M169 234H210V326H238" className="scene-pipe" stroke="#486975" />
            <path d="M169 234H210V326H238" className={pretreatment.inflow===0?'':'scene-flow'} stroke={colors.carbon} style={{opacity:pretreatment.inflow===0?0:1}} />
            <path d={d.septic?"M170 204H475V335":"M170 204H566V310H624"} className="scene-pipe" stroke="#607e8a" />
            <path d={d.septic?"M170 204H475V335":"M170 204H566V310H624"} className="scene-flow" stroke={colors.water} />
            <text x="316" y="189" className="scene-dark-small">
               {d.septic?'Greywater → chamber 3':'Greywater bypass'} · {number(d.septic?driver.gw_q_l_d:(driver.q_l_d || 0) * (1 - p('black_q_share')))} L/d
            </text>
            <text x="183" y="297" className="scene-light-small">
               Blackwater 
            </text>
          </g>
          <g
            role="button"
            tabIndex={0}
            onClick={() => onModel('adm1')}
            onKeyDown={(e) => {
              if (e.key === 'Enter') onModel('adm1');
            }}
            aria-label=" View anaerobic pretreatment model principle "
            className={activeModel === 'adm1' ? 'physical-active' : ''} style={{opacity:pretreatment.bypassed?.5:1}}
          >
            <rect
              x="233"
              y="291"
              width="341"
              height="182"
              rx="12"
              fill="#b9c5b3"
              stroke="#52716a"
              strokeWidth="3"
            />
            {[1, 2, 3].map((i) => {
              const x = d.septic ? [240,350,405][i-1] : 240 + (i - 1) * 110;
              const w=d.septic?[105,50,160][i-1]:105;
              return (
                <g key={i} {...click('exchange' + i)} aria-label={` View No. ${i} Compartment liquid-phase exchange function `}>
                  <rect x={x} y="302" width={w} height="156" rx="5" fill="#e5e9d8" />
                  <rect x={x + 2} y="335" width={w-4} height="121" fill="#6ea69e" />
                  <rect x={x + 2} y="426" width={w-4} height="30" fill="#6e5b43" opacity=".7" />
                  <text x={x + w/2} y="322" textLength={d.septic&&i===2?46:undefined} lengthAdjust="spacingAndGlyphs" textAnchor="middle" className="scene-dark-small">
                     No. {i} Compartment  · {number(p('v' + i))} L
                  </text>
                  <text x={x + w/2} y="370" textLength={d.septic&&i===2?46:undefined} lengthAdjust="spacingAndGlyphs" textAnchor="middle" className="scene-tank-value">
                    TN {number(tank(i))}
                  </text>
                  <text x={x + w/2} y="388" textLength={d.septic&&i===2?46:undefined} lengthAdjust="spacingAndGlyphs" textAnchor="middle" className="scene-tank-small">
                    mg N/L ·  End-of-day inventory 
                  </text>
                  <path
                    d={`M${x + w-24} 325H${x + w+5}V344`}
                    stroke="#567f7c"
                    strokeWidth="5"
                    fill="none"
                  />
                  {(!pretreatment.bypassed?[0, 1, 2]:[]).map((j) => (
                    <circle
                      key={j}
                      className="reaction-bubble"
                      cx={x + w*(j+1)/4}
                      cy={410 - j * 13}
                      r={3 + j}
                      fill="#d8f0de"
                      opacity=".65"
                    />
                  ))}
                </g>
              );
            })}
            <text x="404" y="505" textAnchor="middle" className="scene-light-label">
               {d.septic?'2:1:3 · facultative / oxygen-free / oxygen-free':pretreatment.bypassed?'Three tanks bypassed (no inflow)':'Three-chamber anaerobic pretreatment'}
            </text>
            <text x="404" y="527" textAnchor="middle" className="scene-light-small">
               Hydrolysis  {number(val('hydrolyzed_1'))} / {number(val('hydrolyzed_2'))} /{' '}
              {number(val('hydrolyzed_3'))} g N
            </text>
            <text x="404" y="547" textAnchor="middle" className="scene-light-small">
               Sludge nitrogen stock  {number(s.state.st_sludge)} g N
            </text>
            {d.septic&&<text x="404" y="568" textAnchor="middle" className="scene-light-small">Pretreatment gaseous N {number(val('pretreatment_gas'))} g N/d</text>}
          </g>
          <g {...click('effluent')} aria-label=" View post-pond mixing function ">
            <path d="M574 350H625V310H1194" className="scene-pipe" stroke="#315963" />
            <path d="M574 350H625V310" className={(d.septic?driver.q_l_d:pretreatment.inflow)===0?'':'scene-flow'} style={{opacity:(d.septic?driver.q_l_d:pretreatment.inflow)===0?0:1}} stroke={colors.water} /><path d="M625 310H1194" className="scene-flow" stroke={colors.water} />
            <text x="616" y="195" textAnchor="middle" className="scene-dark-small">
               No nitrogen replenishment  {number(driver.extra_water_l_d)} L/d
            </text>
            <path d="M616 209V306" stroke="#75a9be" strokeWidth="4" fill="none" />
            <path d="M616 209V306" className="scene-flow" stroke={colors.water} />
            <circle cx="625" cy="310" r="8" fill="#87c9ce" stroke="#345e63" />
            <text x="659" y="295" className="scene-light-small">
               Subsurface irrigation  · {number(q)} L/d · TN {number(val('effluent_tn'))} mg/L
            </text>
          </g>
          <g
            role="button"
            tabIndex={0}
            onClick={() => onModel('hydrus')}
            onKeyDown={(e) => {
              if (e.key === 'Enter') onModel('hydrus');
            }}
            aria-label=" View water and transport model principles "
          >
            {[700, 790, 880, 970, 1060, 1150].map((x) => (
              <g key={x}>
                <path d={`M${x} 310V347`} stroke="#4a7782" strokeWidth="3" />
                <path d={`M${x} 310V380`} className="scene-flow" stroke={colors.water} />
              </g>
            ))}
            <path
              d="M661 572H1230M661 286V576"
              stroke="#d6c5a1"
              opacity=".55"
              strokeWidth="1.5"
              fill="none"
            />
            {[0, 0.25, 0.5, 0.75, 1].map((t) => (
              <g key={t}>
                <path d={`M655 ${286 + t * 286}H666`} stroke="#e7d9b8" />
                <text x="651" y={291 + t * 286} textAnchor="end" className="scene-light-small">
                  {number(t * p('soil_depth'))} m
                </text>
              </g>
            ))}
            <rect
              x="675"
              y="349"
              width="538"
              height="218"
              fill="#72c6d7"
              opacity={
                0.03 + (0.12 * s.state.st_soil_water) / (p('theta_s') * p('soil_depth') * 1000)
              }
            />
            <text x="1210" y="589" textAnchor="end" className="scene-light-small">
               Soil layer water storage  {number(s.state.st_soil_water)} mm ·  Average θ{' '}
              {number(s.state.st_soil_water / (p('soil_depth') * 1000))}
            </text>
          </g>
          <g
            role="button"
            tabIndex={0}
            onClick={() => onModel('dssat')}
            onKeyDown={(e) => {
              if (e.key === 'Enter') onModel('dssat');
            }}
            aria-label=" View crop growth model principle "
          >
            {(showStandingPlant(s.state,managed)?[739, 868, 996, 1128]:[]).map((x, i) => (
              <g key={x}>
                <g
                  transform={`translate(${x} 274) scale(${biomassScale * (0.88 + (i % 2) * 0.12)})`}
                >
                  <use href="#scenePlant" />
                </g>
                <g stroke="#ecd5a4" fill="none" opacity=".72" strokeWidth="2">
                  <path
                    d={`M${x} 284q-9 ${rootRatio * 85} 5 ${rootRatio * 150}t-1 ${rootRatio * 120}`}
                  />
                  <path
                    d={`M${x} 299l-27 ${rootRatio * 77} -13 ${rootRatio * 58}M${x} 314l30 ${rootRatio * 90} 10 ${rootRatio * 57}`}
                  />
                </g>
              </g>
            ))}
            <text x="945" y="101" textAnchor="middle" className="scene-dark-label">
               Root depth  {number(s.state.st_root_depth)} m
            </text>
            <text x="945" y="123" textAnchor="middle" className="scene-dark-small">
              {showStandingPlant(s.state,managed)?`Standing dry matter ${number(s.state.st_biomass)} g DM · Plant size represents relative biomass`:'Committed state: bare plot, no standing plant'}
            </text>
          </g>
          <g {...click('crop_uptake')} aria-label=" View crop nitrogen uptake function ">
            <path d="M1090 440V327" className="scene-flow" stroke={colors.crop} />
            <text x="1106" y="396" className="scene-light-small">
               Nitrogen uptake  {number(val('crop_uptake'))}
            </text>
            <text x="1106" y="414" className="scene-light-small">
              g N/d
            </text>
          </g>
          <g
            role="button"
            tabIndex={0}
            onClick={() => onModel('dndc')}
            onKeyDown={(e) => {
              if (e.key === 'Enter') onModel('dndc');
            }}
            aria-label=" View soil carbon-nitrogen model principle "
          >
            {[
              [' Organic nitrogen ', 'st_soil_org', 699, 'mineralization'],
              ['NH₄⁺', 'st_soil_nh', 862, 'nitrification'],
              ['NO₃⁻', 'st_soil_no', 1025, 'denitrification'],
            ].map(([label, key, x, id]) => (
              <g key={String(key)} {...click(String(id))}>
                <rect
                  x={Number(x)}
                  y="455"
                  width="144"
                  height="60"
                  rx="8"
                  fill="#213e3b"
                  fillOpacity=".82"
                  stroke="#c5bb8e"
                />
                <text x={Number(x) + 72} y="478" textAnchor="middle" className="scene-light-label">
                  {label}
                </text>
                <text x={Number(x) + 72} y="500" textAnchor="middle" className="scene-light-small">
                  {number(s.state[String(key)])} g N
                </text>
              </g>
            ))}
            <path d="M842 484H861M1006 484H1023" className="scene-flow" stroke={colors.nitrogen} />
            <text x="806" y="441" textAnchor="middle" className="scene-light-small">
               Mineralization  {number(val('mineralization'))}
            </text>
            <text x="969" y="441" textAnchor="middle" className="scene-light-small">
               Nitrification  {number(val('nitrification'))} g N/d
            </text>
          </g>
          <g {...click('nitrogen_available')} aria-label=" View gaseous nitrogen loss function ">
            <path
              d="M995 453C1046 366 1053 219 1138 165"
              className="scene-flow"
              stroke={colors.gas}
            />
            <rect x="1067" y="145" width="185" height="63" rx="9" fill="#f1d9d7" stroke="#c68e8c" />
            <text x="1160" y="169" textAnchor="middle" className="scene-dark-label">
              N₂ / N₂O / NH₃
            </text>
            <text x="1160" y="193" textAnchor="middle" className="scene-dark-small">
               Gaseous Loss  {number(d.septic?(val('gas_day')??0)-(val('pretreatment_gas')??0):val('gas_day'))} g N/d
            </text>
          </g>
          <g {...click('nitrogen_transport')} aria-label=" View deep leaching function ">
            <path d="M1095 520V623" className="scene-flow" stroke={colors.nitrogen} />
            <path d="M1063 580V622" className="scene-flow" stroke={colors.water} />
            <text x="1045" y="628" textAnchor="end" className="scene-light-small">
               Deep Outlet: Drainage  {number(val('bottom_drain'))} mm/d
            </text>
            <text x="1115" y="627" className="scene-light-small">
               Leaching  {number(val('leach_day'))} g N/d
            </text>
          </g>
          <text x="26" y="610" className="scene-light-small">
             End-of-day inventory submitted per full day; current module’s latest computed flux displayed beside arrows. . 
          </text>
          <text x="26" y="632" className="scene-light-small">
             Click on a facility, reaction library, or flow to view the corresponding model  /  Function and its underlying principles . 
          </text>
        </svg>
      </div>
      <div className="scene-legend">
        {Object.entries({
          water: ' Water flow ',
          nitrogen: ' Nitrogen Transport ',
          carbon: ' Blackwater  /  Substrate ',
          crop: ' Crop uptake ',
          gas: ' Gaseous Losses ',
        }).map(([k, label]) => (
          <span key={k}>
            <i style={{ background: colors[k] }} />
            {label}
          </span>
        ))}
        <span> Dotted lines represent pathways; tanks and plants are process schematics . </span>
      </div>
      <PlantObservation definition={d} snapshot={s} language="en" onCalendar={onPlants} onProcess={onProcess}/>
      <div className="scene-curves">
        {d.septic&&g.producers.field_tn&&<div onClick={()=>onProcess('leach_field_boundary')}><SmallCurve snapshot={s} graph={g} variable="field_tn" label="Actual LEACH FIELD TN" committedOnly flowVariable="field_has_flow"/></div>}
        {[
          ...(d.septic&&g.producers.field_tn?[]:[['effluent_tn','adm1',pretreatment.bypassed?'Bypass influent · Distribution TN':'Mixed TN before allocation']]),
          ['bottom_drain', 'hydrus', ' Water transport  ·  Current day’s drainage '],
          ['gas_day', 'dndc', d.septic?'System gas losses including pretreatment':' Soil transformation · Gaseous Losses '],
          ['crop_uptake', 'dssat', ' Crop module  ·  Current day’s nitrogen uptake '],
          ...(managed?[['plant_n_new','dssat','Standing plant N'],['harvest_export_n','dssat','Harvested N export'],['harvest_residue_n','dssat','Returned harvest residue N']]:[]),
        ].map(([variable, id, label]) => (
          <div key={variable} onClick={() => variable==='field_tn'?onProcess('leach_field_boundary'):onModel(id)}>
            <SmallCurve snapshot={s} graph={g} variable={variable} committedOnly={variable==='field_tn'} flowVariable={variable==='field_tn'?'field_has_flow':undefined} label={label} />
          </div>
        ))}
      </div>
      <div
        className="scene-balance"
        onClick={() => onModel('ledger')}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === 'Enter') onModel('ledger');
        }}
        aria-label=" View complete system nitrogen budget "
      >
        <div className="section-title">
          <h3> Full-day nitrogen fate  ·  Shares the same accounting ledger with the design kernel </h3>
          <span> Independent daily residual  {number(s.last_balance)} g N</span>
        </div>
        <div className="scene-mass-bar">
          {nParts.map(([label, value, color]) => (
            <i
              key={label}
              style={{ width: `${nTotal ? (value / nTotal) * 100 : 0}%`, background: color }}
              title={`${label} ${number(value)} g N`}
            />
          ))}
        </div>
        <div className="scene-mass-labels">
          {nParts.map(([label, value, color]) => (
            <span key={label}>
              <i style={{ background: color }} />
              {label} <b>{number(value)}</b> g N
            </span>
          ))}
        </div>
        {managed&&<div className="scene-plant-fate" aria-label="Plant and harvested N breakdown">
          Standing plant N <strong>{number(fates.plantInventory)}</strong> + cumulative harvest export <strong>{number(fates.harvestExport)}</strong> = <strong>{number(fates.plantGroup)}</strong> g N
          <small>Same committed day: {s.completed}. Standing plants remain inventory; harvest is exported; returned residues enter other system inventory.</small>
        </div>}
      </div>
    </div>
  );
}
