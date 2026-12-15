import {createContext,useContext,useEffect,useMemo,useState,useSyncExternalStore} from 'react';
import type {ReactNode} from 'react';
import katex from 'katex';
import 'katex/dist/katex.min.css';
import './math.css';

type Item={source:string;lhs:string;mode:string};
type Result={source?:string;latex?:string;variables?:{key:string;latex:string}[];error?:string};
type Metadata=Record<string,{label?:string;unit?:string}>;
class Store{
 token:string;cache=new Map<string,Result>();pending=new Map<string,Item>();listeners=new Set<()=>void>();scheduled=false;
 constructor(token:string){this.token=token;}
 subscribe=(listener:()=>void)=>{this.listeners.add(listener);return()=>{this.listeners.delete(listener);};};
 ensure(key:string,item:Item){if(this.cache.has(key)||this.pending.has(key))return;this.pending.set(key,item);if(!this.scheduled){this.scheduled=true;queueMicrotask(()=>void this.flush());}}
 async flush(){
  const batch=[...this.pending].slice(0,200);batch.forEach(([key])=>this.pending.delete(key));
  try{
   const response=await fetch('/api/notation',{method:'POST',headers:{'content-type':'application/json','x-workbench-token':this.token},body:JSON.stringify({items:batch.map(([,item])=>item)})});
   const payload=await response.json();if(!response.ok)throw Error(payload.error||'Formula formatting failed');
   batch.forEach(([key],i)=>this.cache.set(key,payload.items[i]||{error:'Missing formula result'}));
  }catch(error){batch.forEach(([key])=>this.cache.set(key,{error:String(error)}));}
  this.scheduled=false;this.listeners.forEach(listener=>listener());
  if(this.pending.size){this.scheduled=true;queueMicrotask(()=>void this.flush());}
 }
}
const Context=createContext<{store:Store;metadata:Metadata;language:'zh'|'en'}|null>(null);
export function MathProvider({token,metadata,language,children}:{token:string;metadata:Metadata;language:'zh'|'en';children:ReactNode}){
 const store=useMemo(()=>new Store(token),[token]);return <Context.Provider value={{store,metadata,language}}>{children}</Context.Provider>;
}

function rendered(latex:string){return katex.renderToString(latex,{displayMode:true,throwOnError:true,trust:false,strict:'ignore',maxExpand:500,output:'htmlAndMathml'});}
export default function MathFormula({source,lhs='',mode='expression',compact=false,details=true}:{source:string;lhs?:string;mode?:'expression'|'summary';compact?:boolean;details?:boolean}){
 const context=useContext(Context);const [copied,setCopied]=useState(false);
 if(!context)throw Error('MathFormula requires MathProvider');
 const {store,metadata,language}=context;const zh=language==='zh';const key=JSON.stringify([source,lhs,mode]);
 const result=useSyncExternalStore(store.subscribe,()=>store.cache.get(key));
 useEffect(()=>{store.ensure(key,{source,lhs,mode});setCopied(false);},[store,key,source,lhs,mode]);
 const presentation=useMemo(()=>{if(!result?.latex)return {};try{return {html:rendered(result.latex)};}catch(error){return {error:String(error)};}},[result]);
 const error=result?.error||presentation.error;
 return <div className={`traditional-formula nodrag nowheel ${compact?'compact':''}`} data-source={source} data-lhs={lhs}>
  {presentation.html?<div className="math-display" aria-label={zh?'传统数学公式':'Traditional mathematical formula'} dangerouslySetInnerHTML={{__html:presentation.html}}/>:<p className="math-status">{error?(zh?'公式排版未完成，原表达式如下：':'Could not typeset this formula; source shown below:'):(zh?'正在排版公式…':'Typesetting formula…')}<code>{lhs?lhs+' = ':''}{source}</code></p>}
  {details&&<details className="math-source"><summary>{zh?'计算表达式、符号与单位':'Calculation expression, symbols and units'}</summary><code>{lhs?lhs+' = ':''}{source}</code>
   {result?.variables&&result.variables.length>0&&<table><thead><tr><th>{zh?'数学符号':'Symbol'}</th><th>{zh?'程序变量':'Variable'}</th><th>{zh?'含义 / 单位':'Meaning / unit'}</th></tr></thead><tbody>{result.variables.map(variable=><tr key={variable.key}><td><span dangerouslySetInnerHTML={{__html:katex.renderToString(variable.latex,{trust:false,strict:'ignore'})}}/></td><td><code>{variable.key}</code></td><td>{metadata[variable.key]?.label||variable.key}{metadata[variable.key]?.unit?' · '+metadata[variable.key].unit:''}</td></tr>)}</tbody></table>}
   {result?.latex&&<><button type="button" onClick={()=>{void navigator.clipboard.writeText(result.latex!).then(()=>setCopied(true)).catch(()=>setCopied(false));}}>{copied?(zh?'已复制LaTeX':'LaTeX copied'):(zh?'复制LaTeX':'Copy LaTeX')}</button><code className="latex-source">{result.latex}</code></>}
   {mode==='summary'&&<p>{zh?'模型结构说明方程；实际计算函数见各模块。':'Structural overview equation; executable expressions are shown in each module.'}</p>}
   {error&&<p className="math-status" role="status">{error}</p>}
  </details>}
 </div>;
}
