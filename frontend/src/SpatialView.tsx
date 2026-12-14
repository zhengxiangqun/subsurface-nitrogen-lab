import {useEffect,useState,useRef} from 'react';
import {ReactFlow,Background,Controls,useNodesState,Position,MarkerType} from '@xyflow/react';
import type {Node} from '@xyflow/react';
import type {Snapshot} from './types';
import {rateInputLinks} from './spatial_wiring';

type Row=Record<string,number>;
type Spatial={config:Record<string,number|string>;drivers:Row;rate_dependencies:Record<string,string[]>;day:number;concentration_mg_l:number[][][];trace:Row;history:Row[];balance:Row;scope:string};
const stages=[
 {id:'input',title:'Subsurface source',formula:'Mᵢ = effluentᵢ × section width / irrigation area',inputs:'soil_org_in, soil_nh_in [g N/d], area [m²], width, pipe_depth, source_sigma [m]',outputs:'Organic and ammonium mass injected into pipe-depth cells [g N/d]',principle:'Use committed effluent from the editable pretreatment circuit. A normalized Gaussian distributes the source horizontally around the pipe. The section has unit out-of-plane width. No nitrogen is created by the drawing.'},
 {id:'velocity',title:'Prescribed water flow',formula:'v = bottom_drain / (1000 θ); D = D₀ + αv',inputs:'bottom_drain [mm/d], theta, diffusivity [m²/d], dispersivity [m]',outputs:'Downward pore velocity [m/d], dispersion [m²/d]',principle:'The bucket water balance supplies daily drainage. Uniform steady water content and downward flow are prescribed to this transport branch. This does not solve 2-D Richards flow or local pipe wetting.'},
 {id:'hydrolysis',title:'Organic N → NH₄',formula:'ΔM = Morganic [1 − exp(−kh Δt)]',inputs:'Cell organic N [g], hydrolysis rate expression [1/d], temperature [°C]',outputs:'Hydrolyzed organic nitrogen [g N/d]',principle:'First-order hydrolysis transfers mass from immobile organic nitrogen to ammonium in the same cell. The transferred mass is subtracted and added once. Edit the rate expression below.'},
 {id:'nitrification',title:'NH₄ → NO₃',formula:'ΔM = MNH₄ [1 − exp(−kn Δt)]',inputs:'Cell ammonium N [g], nitrification rate expression [1/d], temperature [°C]',outputs:'Nitrified nitrogen [g N/d]',principle:'A first-order reaction converts ammonium to nitrate. This exploratory spatial branch does not partition nitrification N₂O; the circuit model has its own separate gaseous-loss accounting.'},
 {id:'denitrification',title:'NO₃ → gas',formula:'ΔM = MNO₃ [1 − exp(−kd Δt)]',inputs:'Cell nitrate N [g], denitrification rate expression [1/d]',outputs:'Gas loss [g N/d]',principle:'Nitrate is removed into a separately accumulated gas sink. Carbon and redox limitations require additional calibration or a revised rate law; the current default is a declared first-order approximation.'},
 {id:'uptake',title:'Root-zone uptake',formula:'ΔM = Mmineral [1 − exp(−ku Δt)] · I(z < root depth)',inputs:'NH₄ and NO₃ cell mass, root_depth [m], uptake rate [1/d], season_activity',outputs:'Root uptake [g N/d]',principle:'A depth mask limits first-order mineral-N uptake to rooted cells. This spatial branch uses a prescribed root depth and does not feed a second uptake value back into the lumped crop model.'},
 {id:'leach',title:'Finite-volume transport',formula:'Fadv = v M Δt/Δz; Fdiff = D Δt (Mleft − Mright)/Δx²',inputs:'NH₄ and NO₃ cell masses, v, D, grid size, NH₄ retardation R',outputs:'Updated concentration field and bottom leaching [g N/d]',principle:'Conservative pairwise diffusion and first-order upwind downward advection. Closed sides/top; zero diffusive bottom flux and free advective bottom outflow. NH₄ velocity and dispersion are divided by R. Adaptive CFL substeps preserve nonnegative cells. Organic N is immobile. Each substep transports first, then follows the displayed editable reaction sequence.'},
 {id:'stock',title:'Independent mass ledger',formula:'Input − stock − gas − uptake − bottom export = residual',inputs:'Raw injected mass and all spatial cell/sink masses [g N]',outputs:'Cumulative nitrogen residual [g N]',principle:'A separate control volume checks every spatial day. It starts with zero background nitrogen to show the wastewater plume. This diagnostic branch shares effluent and time with the circuit but is not added to the circuit soil ledger.'},
];

function Spark({rows,field}:{rows:Row[];field:string}){
 const maximum=Math.max(1e-9,...rows.map(r=>Math.abs(r[field]||0)));
 return <svg viewBox="0 0 220 60" role="img" aria-label={`${field} calculated daily curve`}><path d="M0 54H220" stroke="#637c8d"/><path d={rows.map((r,i)=>`${i?'L':'M'}${i*220/Math.max(1,rows.length-1)},${54-(r[field]||0)/maximum*48}`).join(' ')} fill="none" stroke="#64d9c1" strokeWidth="2"/></svg>;
}

const positions:Record<string,{x:number;y:number}>={input:{x:0,y:0},velocity:{x:0,y:300},leach:{x:350,y:0},hydrolysis:{x:700,y:0},nitrification:{x:1050,y:0},denitrification:{x:1050,y:340},uptake:{x:700,y:340},stock:{x:350,y:670}};
const links=[
 ['boundary','input','Effluent N, area'],['boundary','velocity','Drainage'],['boundary','hydrolysis','Temperature'],['boundary','nitrification','Temperature'],['boundary','denitrification','Temperature'],['boundary','uptake','Season activity'],['settings','input','width, pipe_depth, source_sigma'],['settings','velocity','θ, D₀, α'],['settings','leach','R, grid geometry'],['settings','hydrolysis','kh(T)'],['settings','nitrification','kn(T)'],['settings','denitrification','kd(T)'],['settings','uptake','ku(season), root depth'],
 ['input','leach','Injected cell mass'],['velocity','leach','v, D'],['leach','hydrolysis','Transported organic / NH₄ / NO₃'],['hydrolysis','nitrification','NH₄ after hydrolysis'],['nitrification','denitrification','NO₃ after nitrification'],['denitrification','uptake','Mineral N after gas loss'],['uptake','leach','Updated cell mass → next substep'],['input','stock','Raw injected mass'],['leach','stock','Bottom export'],['denitrification','stock','Gas sink'],['uptake','stock','Root uptake / remaining stock'],
];
function Circuit({data,running,onSelect,onRewire,token,onError}:{data:Spatial;running:boolean;onSelect:(id:string)=>void;onRewire:(source:string,target:string)=>void;token:string;onError:(message:string)=>void}){
 const [nodes,setNodes,onNodesChange]=useNodesState<Node>(stages.map(s=>({id:s.id,position:positions[s.id],data:{label:s.title},sourcePosition:Position.Right,targetPosition:Position.Left,style:{width:270,background:'#132b3a',color:'#d8edf2',border:'1px solid #4b7d8e',borderRadius:10}})));
 const [layoutLoaded,setLayoutLoaded]=useState(false);const saves=useRef(Promise.resolve());
 useEffect(()=>{let active=true;fetch('/api/bootstrap').then(r=>r.json()).then(v=>{if(active){setNodes(previous=>previous.map(n=>({...n,position:v.definition.layout['chip-spatial-'+n.id]||n.position})));setLayoutLoaded(true);}}).catch(()=>active&&setLayoutLoaded(true));return()=>{active=false;};},[token,setNodes]);
 function savePosition(node:Node){const body={positions:{['chip-spatial-'+node.id]:node.position}};saves.current=saves.current.catch(()=>undefined).then(async()=>{const r=await fetch('/api/layout',{method:'POST',headers:{'content-type':'application/json','x-workbench-token':token},body:JSON.stringify(body)});if(!r.ok)throw Error((await r.json()).error);}).catch(e=>onError('Layout save failed: '+String(e)));}
 const live:Node[]=nodes.map(n=>({...n,data:{label:<div className="spatial-circuit-label"><strong>{stages.find(s=>s.id===n.id)!.title}</strong><code>{stages.find(s=>s.id===n.id)!.formula}</code><span>{(data.trace[n.id]||0).toPrecision(4)} {n.id==='velocity'?'m/d':n.id==='stock'?'g N':'g N/day'}</span><Spark rows={data.history} field={n.id}/></div>}}));
 live.push({id:'boundary',draggable:false,position:{x:-380,y:0},sourcePosition:Position.Right,data:{label:<div><strong>Committed process outputs</strong>{Object.entries(data.drivers).map(([k,v])=><p key={k}>{k}: {v.toPrecision(4)}</p>)}</div>},style:{width:260,background:'#192c44',color:'#cbe4ec'}});
 live.push({id:'settings',draggable:false,position:{x:-380,y:500},sourcePosition:Position.Right,data:{label:<div><strong>Spatial parameter pins</strong><p>θ, D₀, α, R, grid, width, pipe depth, source_sigma, root depth</p><p>kh(T), kn(T), kd(T), ku(season)</p><p>Edit their values and expressions below</p></div>},style:{width:260,background:'#332942',color:'#e2d3f3'}});
 const order=String(data.config.reaction_order).split(',');
 const isReaction=(id:string)=>['hydrolysis','nitrification','denitrification','uptake'].includes(id);
 const actualLinks=links.filter(([s,t])=>!((s==='leach'&&isReaction(t))||(isReaction(s)&&(isReaction(t)||t==='leach'))));
 const forcingLinks=rateInputLinks(data.rate_dependencies||{});
 for(let i=actualLinks.length-1;i>=0;i--){const [s,t]=actualLinks[i];if(s==='boundary'&&isReaction(t))actualLinks.splice(i,1);else if(s==='settings'&&isReaction(t))actualLinks[i]=[s,t,`${t} = ${data.config[t]} [1/d]`];}
 actualLinks.push(...forcingLinks,['boundary','stock','day (record timestamp)']);
 actualLinks.push(['leach',order[0],'Transported cell state']);
 order.slice(1).forEach((id,i)=>actualLinks.push([order[i],id,'Updated cell state']));
 actualLinks.push([order.at(-1)!,'leach','Cell state → next substep']);
 const edges=actualLinks.map(([source,target,label],i)=>({id:`spatial-${i}`,source,target,label,animated:running,style:{stroke:source==='velocity'?'#b9a8ff':'#65d9b8',strokeDasharray:label.includes('next substep')?'6 4':undefined},labelStyle:{fill:'#d8edf2',fontSize:11},labelBgStyle:{fill:'#162b39'},markerEnd:{type:MarkerType.ArrowClosed,color:'#65d9b8'}}));
 return <div style={{height:640,border:'1px solid #40616f',marginBottom:18}}><ReactFlow nodes={live} edges={edges} onNodesChange={onNodesChange} nodesDraggable={layoutLoaded} autoPanOnNodeDrag={false} onNodeDragStop={(_,node)=>savePosition(node)} onNodeClick={(_,node)=>{if(stages.some(s=>s.id===node.id))onSelect(node.id);}} onConnect={c=>{if(c.source&&c.target)onRewire(c.source,c.target);}} fitView minZoom={.2} maxZoom={1.5}><Background/><Controls showInteractive={false}/></ReactFlow></div>;
}

export default function SpatialView({snapshot,token}:{snapshot:Snapshot;token:string}){
 const [data,setData]=useState<Spatial|null>(null),[draft,setDraft]=useState<Record<string,number|string>>({}),[species,setSpecies]=useState(2),[selected,setSelected]=useState('input'),[error,setError]=useState(''),[busy,setBusy]=useState(false),[dirty,setDirty]=useState(false);
 const explanation=useRef<HTMLElement|null>(null);
 useEffect(()=>{let active=true;fetch('/api/spatial').then(async r=>{const v=await r.json();if(!r.ok)throw Error(v.error);if(active){setData(v);if(!dirty)setDraft(v.config);setError('');}}).catch(e=>active&&setError(String(e)));return()=>{active=false;};},[snapshot.completed,snapshot.revision,dirty]);
 async function apply(config=draft){setBusy(true);try{const r=await fetch('/api/spatial/config',{method:'POST',headers:{'content-type':'application/json','x-workbench-token':token},body:JSON.stringify(config)});const v=await r.json();if(!r.ok)throw Error(v.error);setData(v);setDraft(v.config);setDirty(false);setError('');}catch(e){setError(String(e));}finally{setBusy(false);}}
 function rewire(source:string,target:string){
  const reactions=['hydrolysis','nitrification','denitrification','uptake'];
  if(dirty){setError('Apply or discard pending parameter edits before rewiring.');return;}
  if(!data||!reactions.includes(source)||!reactions.includes(target)||source===target){setError('Connect the output handle of one reaction block to the input handle of another. Transport geometry and the mass ledger retain their conservative boundary connections. Edit upstream source wiring in the process circuit.');return;}
  const order=String(data.config.reaction_order).split(',').filter(id=>id!==target);order.splice(order.indexOf(source)+1,0,target);
  void apply({...data.config,reaction_order:order.join(',')});
 }
 function save(){if(!data)return;const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='subsurface-nitrogen-results.json';a.click();URL.revokeObjectURL(url);}
 async function pauseForEdit(){try{const r=await fetch('/api/control',{method:'POST',headers:{'content-type':'application/json','x-workbench-token':token},body:JSON.stringify({action:'pause'})});if(!r.ok)throw Error('Could not pause the simulation');}catch(e){setError(String(e));}}
 if(!data)return <p role="status">{error||'Computing the spatial branch from committed process days…'}</p>;
 const grid=data.concentration_mg_l[species],maximum=Math.max(1e-12,...grid.flat()),stage=stages.find(s=>s.id===selected)!;
 const c=data.config, w=Number(c.width),h=Number(c.depth),cellW=640/Number(c.nx),cellH=360/Number(c.nz);
 return <div className="spatial-workspace">
  <h2>Decentralized wastewater subsurface irrigation · nitrogen transport</h2>
  <p>Day {data.day} / {snapshot.completed} committed process days · {snapshot.running?'Running':'Paused'} · shared effluent and simulation clock</p>
  <p className="spatial-boundary">Exploratory 2-D transport with prescribed flow. This is a separate downstream diagnostic soil branch; it does not solve Richards flow and has no site calibration. Color scale changes with the current maximum; the numeric legend gives absolute concentration.</p>
  {error&&<p role="alert" className="error-banner">{error}</p>}
  <div className="row-buttons">{['Organic N (immobile equivalent)','Aqueous NH₄-N','Aqueous NO₃-N'].map((name,i)=><button key={name} aria-pressed={species===i} onClick={()=>setSpecies(i)}>{name}</button>)}<button onClick={save}>Export spatial results + configuration</button></div>
  <svg className="plume-map" viewBox="0 0 760 435" role="img" aria-label="Calculated two-dimensional soil nitrogen concentration field">
   <defs><linearGradient id="concentration-scale"><stop stopColor="hsl(225 80% 25%)"/><stop offset="1" stopColor="hsl(0 80% 50%)"/></linearGradient></defs>
   <g transform="translate(70 35)">{grid.map((row,z)=>row.map((value,x)=><rect key={`${z}-${x}`} x={x*cellW} y={z*cellH} width={cellW+.1} height={cellH+.1} fill={`hsl(${225-225*value/maximum} 80% ${25+25*value/maximum}%)`}><title>x={(x+.5)*w/Number(c.nx)} m; depth={(z+.5)*h/Number(c.nz)} m; {value.toPrecision(5)} mg N/L</title></rect>))}
   <circle cx="320" cy={Number(c.pipe_depth)/h*360} r="7" fill="#fff" stroke="#0c2230" strokeWidth="3"/><text x="332" y={Number(c.pipe_depth)/h*360-10} fill="white">Subsurface pipe</text>
   <path d={`M0 ${Number(c.root_depth)/h*360}H640`} stroke="#a7f5bb" strokeDasharray="6 5"/><text x="5" y={Number(c.root_depth)/h*360-6} fill="#c8ffcf">Root-zone limit</text>
   </g><text x="70" y="20" fill="#cbdde9">0 m</text><text x="690" y="20" fill="#cbdde9">{w} m</text><text x="4" y="42" fill="#cbdde9">0 m</text><text x="4" y="395" fill="#cbdde9">{h} m</text>
   <rect x="70" y="410" width="250" height="12" fill="url(#concentration-scale)"/><text x="335" y="421" fill="#cbdde9">0 → {maximum.toPrecision(4)} mg N/L</text>
  </svg>
  <div className="spatial-ledger">{Object.entries(data.balance).map(([key,value])=><span key={key}>{key}: <strong>{value.toPrecision(5)}</strong> g N</span>)}</div>
  <h3>Executable internal circuit</h3><p>Click a block for its connected inputs, outputs, equations and role. All curves use calculated values. The operation order within each CFL substep is stated in the transport block.</p>
  <p>Drag blocks to arrange them. Drag a reaction output pin onto another reaction input pin to change the actual operator sequence; the completed days are recomputed. Current order: {String(data.config.reaction_order).replaceAll(',', ' → ')}. Transport and ledger boundary links preserve the conservative scheme.</p>
  <Circuit data={data} running={snapshot.running} onSelect={id=>{setSelected(id);requestAnimationFrame(()=>explanation.current?.scrollIntoView({block:'nearest',behavior:'smooth'}));}} onRewire={rewire} token={token} onError={setError}/>
  <article ref={explanation} className="spatial-explanation"><h3>{stage.title}</h3><p>{stage.principle}</p><p><strong>Input pins: </strong>{stage.inputs}</p><p><strong>Output pins: </strong>{stage.outputs}</p><code>{stage.formula}</code></article>
  <details open>
   <summary>Edit spatial parameters and reaction functions</summary>
   <p>Focusing an input pauses the shared clock. Applying edits validates formulas and replays committed days. Rate variables: temperature_c, season_activity, day. Rates: 1/d; dimensions: m; D: m²/d; dispersivity: m.</p>
   {dirty&&<p role="status">Unapplied edits are retained while simulation snapshots refresh.</p>}
   <div className="spatial-parameters">{Object.entries(draft).map(([key,value])=><label key={key}>{key}<input aria-label={`Spatial ${key}`} type={typeof value==='number'?'number':'text'} step="any" value={value} onFocus={()=>void pauseForEdit()} onChange={e=>{setDirty(true);setDraft({...draft,[key]:typeof value==='number'?Number(e.target.value):e.target.value});}}/></label>)}</div>
   <button disabled={busy} onClick={()=>void apply()}>{busy?'Recomputing…':'Validate, apply and replay'}</button>
  </details>
 </div>;
}
