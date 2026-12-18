import type {Graph,Snapshot} from './types';
// A step-integrated function value cannot be presented as a daily mass/rate.
export function dailyObservation(g:Graph,s:Snapshot,key:string){
 const trace=s.trace[g.producers[key]];
 if(g.variables[key]?.aggregation){const row=s.history.at(-1);return {day:row?.day,value:row?.[key],scope:'committed_daily'};}
 return {day:trace?.day,value:trace?.outputs[key],scope:'module'};
}
