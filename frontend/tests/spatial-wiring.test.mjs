import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {rateInputLinks} from '../src/spatial_wiring.ts';
const examples=JSON.parse(readFileSync(new URL('./spatial-wiring-fixture.json',import.meta.url)));
test('Spatial rate pins follow actual backend AST dependencies after formula edits',()=>{
 for(const example of examples){
  const wires=rateInputLinks(example.dependencies);
  for(const [stage,deps] of Object.entries(example.dependencies)){
   const actual=wires.filter(w=>w[1]===stage);
   assert.equal(actual.length,deps.length?1:0);
   if(deps.length)assert.deepEqual(actual[0][2].split(', '),[...deps].sort());
  }
 }
 assert.equal(rateInputLinks(examples[1].dependencies).find(w=>w[1]==='hydrolysis')[2],'season_activity');
});

test('Local moisture and edited hydraulic parameters connect to their actual function',async()=>{
 const {hydraulicInputLinks}=await import('../src/spatial_wiring.ts');
 assert.deepEqual(rateInputLinks({nitrification:['temperature_c','water_saturation']}),[['boundary','nitrification','temperature_c'],['retention','nitrification','water_saturation']]);
 const wires=hydraulicInputLinks({conductivity:['ksat','theta_s'],retention:['h','ksat','n']},{ksat:.2,theta_s:.43,vg_n:1.56});
 assert.ok(wires.some(w=>w[0]==='settings'&&w[1]==='conductivity'&&w[2]==='theta_s=0.43'));
 assert.ok(wires.some(w=>w[1]==='retention'&&w[2]==='ksat=0.2'));
 assert.ok(wires.some(w=>w[1]==='retention'&&w[2]==='vg_n=1.56'));
});
