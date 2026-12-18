import assert from 'node:assert/strict';
import {test} from 'node:test';
import {driverTableCSV,resizeDriverRows} from '../src/driver_entries.ts';
const fields=[{key:'day',label:'Day',unit:'d',min:1,max:3660,default:null},{key:'q_l_d',label:'Flow',unit:'L/d',min:0,max:1e7,default:400},{key:'tn_mg_l',label:'TN',unit:'mg N/L',min:0,max:1e5,default:60},{key:'temperature_c',label:'Temperature',unit:'C',min:-60,max:60,default:20}];
test('Table entry preserves a measured zero and omits only explicitly selected defaults',()=>{const csv=driverTableCSV(fields,[{q_l_d:'0',tn_mg_l:'0'}],1,new Set(['temperature_c']));assert.ok(csv.includes('"1","0","0"'));assert.ok(!csv.includes('temperature_c'));});
test('Blank numeric values cannot silently become zero or a default',()=>{assert.throws(()=>driverTableCSV(fields,[{q_l_d:' ',tn_mg_l:'60'}],1,new Set(['temperature_c'])),/missing/);assert.throws(()=>driverTableCSV(fields,[{q_l_d:'400',tn_mg_l:'60',temperature_c:''}],1,new Set()),/missing/);});
test('Finite ranges and append horizon are checked before CSV preview',()=>{for(const q of ['NaN','Infinity','-1'])assert.throws(()=>driverTableCSV(fields,[{q_l_d:q,tn_mg_l:'60'}],1,new Set(['temperature_c'])));assert.throws(()=>driverTableCSV(fields,[{q_l_d:'1',tn_mg_l:'1'},{q_l_d:'1',tn_mg_l:'1'}],3660,new Set(['temperature_c'])));assert.ok(driverTableCSV(fields,[{q_l_d:'1',tn_mg_l:'1'}],3660,new Set(['temperature_c'])).includes('"3660"'));});
test('Resizing a draft preserves existing rows without copying one measurement into future days',()=>{const old=[{q_l_d:'123'}],next=resizeDriverRows(old,3);assert.deepEqual(next,[{q_l_d:'123'},{},{}]);next[0].q_l_d='999';assert.equal(old[0].q_l_d,'123');});

test('Two-stream fields require explicit values; derived aggregate columns are not re-entered',()=>{
 const active=[...fields.map(f=>['q_l_d','tn_mg_l'].includes(f.key)?{...f,derived:true,required:false}:f),{key:'gw_no3_mg_l',label:'Grey nitrate',unit:'mg N/L',min:0,max:1e5,default:null,required:true}];
 assert.throws(()=>driverTableCSV(active,[{}],1,new Set(['temperature_c'])),/missing/);
 const csv=driverTableCSV(active,[{gw_no3_mg_l:'0'}],1,new Set(['temperature_c']));
 assert.ok(csv.includes('gw_no3_mg_l'));assert.ok(!csv.includes('q_l_d'));assert.ok(!csv.includes('tn_mg_l'));
});
