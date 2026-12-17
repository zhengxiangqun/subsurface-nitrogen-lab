import type {Definition,Field,Graph} from './types';

export function driverUsage(def:Definition,graph:Graph,key:string){
  const direct=Object.entries(graph.output_dependencies).filter(([,deps])=>deps.includes(key)).map(([out])=>out);
  const touched=new Set([key]);let changed=true;
  while(changed){changed=false;for(const [out,deps] of Object.entries(graph.output_dependencies))if(!touched.has(out)&&deps.some(d=>touched.has(d))){touched.add(out);changed=true;}}
  const finals=new Set(Object.values(def.model_outputs).flat());
  return {direct:direct.map(out=>({out,node:def.nodes.find(n=>Object.hasOwn(n.outputs,out))!})),finals:[...touched].filter(k=>finals.has(k)),states:Object.entries(def.commits).filter(([,out])=>touched.has(out)).map(([s])=>s),connected:!graph.connection_check.unconnected_inputs.includes(key)};
}

export function addDriver(def:Definition,fields:Field[],field:Field,target?:{node:string;output:string;expr:string}){
  if(!/^[A-Za-z][A-Za-z0-9_]{0,63}$/.test(field.key)||/^(p_|st_)/.test(field.key))throw Error('变量名无效 / Invalid driver identifier');
  if(fields.some(f=>f.key===field.key)||Object.hasOwn(def.parameters,field.key)||Object.hasOwn(def.states,field.key)||['pi','initial_n'].includes(field.key)||def.nodes.some(n=>Object.hasOwn(n.outputs,field.key)))throw Error('变量名已存在 / Variable already exists');
  if(!field.label.trim()||!field.unit.trim()||![field.min,field.max,field.default].every(v=>typeof v==='number'&&Number.isFinite(v))||field.min>field.max||field.default!<field.min||field.default!>field.max)throw Error('名称、单位、默认值或范围无效 / Invalid label, unit, default or range');
  const next=structuredClone(def);next.input_fields=[...fields,field];
  if(target){const node=next.nodes.find(n=>n.id===target.node);if(!node?.outputs[target.output])throw Error('请选择实际函数输出 / Select an actual output');const identifiers=new Set<string>(target.expr.match(/[A-Za-z][A-Za-z0-9_]*/g)||[]);if(!identifiers.has(field.key))throw Error('公式必须实际引用新针脚 / Formula must reference the new driver');node.outputs[target.output].expr=target.expr;}
  return next;
}
