/** Rate-input wires come from the backend's validated expression AST. */
export function rateInputLinks(dependencies:Record<string,string[]>):string[][] {
 return ['hydrolysis','nitrification','denitrification','uptake']
  .filter(stage=>(dependencies[stage]||[]).length>0)
  .map(stage=>['boundary',stage,[...dependencies[stage]].sort().join(', ')]);
}
