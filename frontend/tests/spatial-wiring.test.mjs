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
