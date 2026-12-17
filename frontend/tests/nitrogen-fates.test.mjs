import {test} from 'node:test';
import assert from 'node:assert/strict';
import {nitrogenFates} from '../src/nitrogen_fates.ts';
const states=['soil','tank','st_plant_n'];
const base={soil:600,tank:200,st_plant_n:100,st_cum_harvest:0,st_cum_crop:250,st_cum_gas:20,st_cum_leach:80};
test('Standing plant inventory joins harvest export and is removed from the other inventory',()=>{
  const f=nitrogenFates(states,base,true);
  assert.equal(f.systemInventory,900);assert.equal(f.otherInventory,800);
  assert.equal(f.plantGroup,100);assert.equal(f.total,1000);
  assert.equal(f.total,f.systemInventory+base.st_cum_harvest+base.st_cum_gas+base.st_cum_leach);
});
test('Harvest and regrowth redistribute nitrogen without duplicating standing N or returned residues',()=>{
  for(const [standing,harvest,residue] of [[40,50,10],[0,85,15],[100,0,0]]){
    const f=nitrogenFates(states,{...base,soil:600+residue,st_plant_n:standing,st_cum_harvest:harvest},true);
    assert.equal(f.plantGroup,standing+harvest);assert.equal(f.otherInventory,800+residue);assert.equal(f.total,1000);
  }
});
test('Grouped plant N includes initial/transplanted stock rather than substituting cumulative uptake',()=>{
  const f=nitrogenFates(states,{...base,st_plant_n:25,st_cum_crop:0,st_cum_harvest:15},true);
  assert.equal(f.plantGroup,40);assert.equal(f.cropDestination,40);
});
test('Custom physical inventories remain in other inventory; legacy uptake-export accounting is preserved',()=>{
  const f=nitrogenFates([...states,'custom'],{...base,custom:7},true);assert.equal(f.otherInventory,807);assert.equal(f.total,1007);
  const old=nitrogenFates(['soil','tank'],base,false);assert.equal(old.otherInventory,800);assert.equal(old.cropDestination,250);assert.equal(old.total,1150);
});

test('Unapplied effluent is a separate external destination, never plant uptake or treatment removal',()=>{
 const f=nitrogenFates(states,{...base,st_cum_diverted:45},true);assert.equal(f.diverted,45);assert.equal(f.total,1045);assert.equal(f.cropDestination,100);
});
