import {test} from 'node:test';
import assert from 'node:assert/strict';
import {tnBoundary} from '../src/tn_boundary.ts';
const r={day:140,tank_tn_3:40,third_effluent_tn:40,septic_q3:300,soil_water_mm:5,soil_org_in:2,soil_nh_in:4,soil_no_in:2};
test('TN comparison uses one committed day and actual allocated mass/water',()=>{
 const v=tnBoundary([r],40);assert.equal(v.day,140);assert.equal(v.pool,40);assert.equal(v.outlet,40);assert.equal(v.field,40);assert.equal(v.water,200);assert.equal(v.n,8);
});
test('No application means undefined concentration, not a zero measured TN',()=>{
 assert.equal(tnBoundary([{...r,soil_water_mm:0,soil_org_in:0,soil_nh_in:0,soil_no_in:0}],40).field,null);
 assert.equal(tnBoundary([{...r,septic_q3:0}],40).outlet,null);
 assert.equal(tnBoundary([],40),null);
});
test('Supplemental clean water dilutes while proportional diversion leaves concentration unchanged',()=>{
 const dilute={...r,soil_water_mm:10};assert.equal(tnBoundary([dilute],40).field,20);
 const half={...dilute,soil_water_mm:5,soil_org_in:1,soil_nh_in:2,soil_no_in:1};assert.equal(tnBoundary([half],40).field,20);
});
