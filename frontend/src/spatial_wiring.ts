/** Rate-input wires come from the backend's validated expression AST. */
export function rateInputLinks(dependencies:Record<string,string[]>):string[][] {
 return ['hydrolysis','nitrification','denitrification','uptake'].flatMap(stage=>{
  const deps=dependencies[stage]||[];
  const local=deps.filter(k=>['water_content','water_saturation'].includes(k));
  const boundary=deps.filter(k=>!local.includes(k));
  return [...(boundary.length?[['boundary',stage,boundary.sort().join(', ')]]:[]),...(local.length?[['retention',stage,local.sort().join(', ')]]:[])];
 });
}

/** Hydraulic functions may be edited to consume different parameter pins. */
export function hydraulicInputLinks(dependencies:Record<string,string[]>,config:Record<string,number|string>):string[][] {
 return ['retention','conductivity','water_stress'].flatMap(stage=>(dependencies[stage]||[]).map(dep=>{
  const pin=dep==='n'?'vg_n':dep;
  return [dep==='h'?'velocity':['Se','water_content'].includes(dep)?'retention':'settings',stage,pin+(pin in config?'='+config[pin]:'')];
 }));
}
