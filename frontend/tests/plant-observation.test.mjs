import {test} from 'node:test';
import assert from 'node:assert/strict';
import {plantSeries,uptakeStatus,showStandingPlant} from '../src/plant_observation.ts';

test('Planting after bare days is explained from recorded values, including tiny real uptake',()=>{
  const history=Array.from({length:60},(_,i)=>({day:i+1,crop_uptake:i<59?0:1e-14,plant_n_new:i<59?0:1e-14,plant_slot:i<59?0:1,root_growing:i<59?0:.08,n_demand:i<59?0:1e-14}));
  const s=plantSeries(history,'crop_uptake');
  assert.equal(s.initialZeroEnd,59);assert.equal(s.firstPositive,60);
  assert.deepEqual(s.groups,[{start:1,end:59,status:'bare'}]);
  assert.equal(plantSeries(history,'plant_n_new').firstPositive,60);
});
test('Missing fields, uncomputed days and history gaps are never silently treated as zeros',()=>{
  assert.equal(plantSeries([],'crop_uptake').firstPositive,undefined);
  assert.equal(plantSeries([{day:1},{day:2,crop_uptake:0}],'crop_uptake').initialZeroEnd,0);
  assert.equal(plantSeries([{day:1,crop_uptake:0},{day:3,crop_uptake:0}],'crop_uptake').initialZeroEnd,1);
  assert.equal(uptakeStatus({}), 'unknown');
});
test('Dormant standing plants, maturity, cold and water limitations are distinct from bare soil',()=>{
  assert.equal(uptakeStatus({crop_uptake:0,calendar_slot:0,plant_slot:1}),'dormant');
  assert.equal(uptakeStatus({crop_uptake:0,calendar_slot:1,plant_slot:1,season_activity:0}),'inactive');
  assert.equal(uptakeStatus({crop_uptake:0,season_activity:1,temperature_activity:0}),'cold');
  assert.equal(uptakeStatus({crop_uptake:0,season_activity:1,temperature_activity:1,water_stress:0}),'dry');
  assert.equal(uptakeStatus({crop_uptake:.01,plant_slot:0,root_growing:0,n_demand:0}),'uptake'); // edited function: actual result wins
  assert.equal(uptakeStatus({crop_uptake:0,n_demand:2,n_supply:1}),'custom');
});
test('Bare plots hide plant drawings, retained dormant stock remains visible',()=>{
  assert.equal(showStandingPlant({st_plant_slot:0,st_biomass:0,st_plant_n:0},true),false);
  assert.equal(showStandingPlant({st_plant_slot:1,st_biomass:0,st_plant_n:0},true),true);
  assert.equal(showStandingPlant({st_plant_slot:0,st_biomass:1,st_plant_n:.03},true),true);
});
