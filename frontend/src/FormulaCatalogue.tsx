import {useState} from 'react';
import type {Definition} from './types';
import MathFormula from './MathFormula';

export default function FormulaCatalogue({definition,language}:{definition:Definition;language:'zh'|'en'}){
 const [open,setOpen]=useState(false),[model,setModel]=useState('all');const zh=language==='zh';
 const nodes=definition.nodes.filter(node=>model==='all'||node.model===model);
 const count=nodes.reduce((n,node)=>n+Object.keys(node.outputs).length,0);
 return <><button type="button" onClick={()=>setOpen(true)}>{zh?'数学公式总表':'Mathematical formula catalogue'}</button>{open&&<div className="modal-backdrop"><section className="formula-catalogue" role="dialog" aria-modal="true" aria-label={zh?'全部计算公式':'All calculation formulas'}>
  <div className="row-buttons"><h2>{zh?'传统数学公式总表':'Traditional mathematical formulas'}</h2><button onClick={()=>setOpen(false)}>{zh?'关闭公式总表':'Close formula catalogue'}</button></div>
  <p>{zh?'当前模型的真实计算表达式自动排版；变量对照保留原程序名称，修改计算表达式后同步更新。':'Typeset directly from the current executable expressions. Symbol legends retain program identifiers; expression edits update the mathematics.'}</p>
  <label>{zh?'选择模型':'Select model'}<select aria-label={zh?'公式总表模型':'Formula catalogue model'} value={model} onChange={e=>setModel(e.target.value)}><option value="all">{zh?'全部模型':'All models'}</option>{definition.models.map(m=><option key={m.id} value={m.id}>{m.title}</option>)}</select></label>
  <p>{zh?`共 ${nodes.length} 个函数模块、${count} 个计算公式`:`${nodes.length} function modules; ${count} executable formulas`}</p>
  {nodes.map(node=><article key={node.id} className="formula-catalogue-node"><h3>{node.title}</h3><p>{node.description}</p>{Object.entries(node.outputs).map(([key,output])=><div key={key} data-formula-output={key}><strong>{output.label} · {output.unit}</strong><MathFormula lhs={key} source={output.expr}/></div>)}</article>)}
 </section></div>}</>;
}
