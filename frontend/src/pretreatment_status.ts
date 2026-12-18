/** Route status is derived from actual source outputs and committed inventories. */
export function pretreatmentStatus(state:Record<string,number>,inflow:unknown,nitrogen:unknown,rawFlow:unknown){
 const inventory=[1,2,3].map(i=>{
  const a=state[`st_tank${i}_org`],b=state[`st_tank${i}_nh`];
  return Number.isFinite(a)&&Number.isFinite(b)?a+b:null;
 });
 const q=typeof inflow==='number'&&Number.isFinite(inflow)?inflow:null;
 const n=typeof nitrogen==='number'&&Number.isFinite(nitrogen)?nitrogen:null;
 const bypassed=q===0&&n===0&&typeof rawFlow==='number'&&rawFlow>0&&inventory.every(v=>v===0);
 return {bypassed,inventory,inflow:q,nitrogen:n};
}
