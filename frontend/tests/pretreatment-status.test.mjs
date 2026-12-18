import {test} from 'node:test';
import assert from 'node:assert/strict';
import {pretreatmentStatus} from '../src/pretreatment_status.ts';
const zero=Object.fromEntries([1,2,3].flatMap(i=>['org','nh'].map(k=>[`st_tank${i}_${k}`,0])));
test('Empty tanks with zero routed flow and N show bypass, not apparent active treatment',()=>assert.equal(pretreatmentStatus(zero,0,0,400).bypassed,true));
test('Residual tank N, active loading and zero wastewater are distinct from bypass',()=>{assert.equal(pretreatmentStatus({...zero,st_tank1_nh:2},0,0,400).bypassed,false);assert.equal(pretreatmentStatus(zero,100,4,400).bypassed,false);assert.equal(pretreatmentStatus(zero,0,0,0).bypassed,false);});
test('Uncomputed flow and missing tank states are not invented zeros',()=>{assert.equal(pretreatmentStatus(zero,undefined,undefined,400).bypassed,false);assert.equal(pretreatmentStatus({},0,0,400).inventory[0],null);assert.equal(pretreatmentStatus({},0,0,400).bypassed,false);});
