import { test } from 'node:test';
import assert from 'node:assert/strict';
import { finitePoint, keepHeaderVisible, positionChanges } from '../src/layout.ts';

test('Missing position on drag end preserves the last coordinates', () => {
  const before = { node: { x: 150, y: 220 } };
  const after = positionChanges(before, [{id:'node',type:'position',dragging:false}]);
  assert.equal(after, before);
});

test('Rapid drag updates retain other node positions', () => {
  let positions = { a:{x:1,y:2}, b:{x:3,y:4} };
  for (let i=0;i<60;i++) positions=positionChanges(positions,[{id:'a',type:'position',position:{x:i,y:i*2}}]);
  assert.deepEqual(positions,{a:{x:59,y:118},b:{x:3,y:4}});
});

test('Nonfinite and missing coordinates cannot overwrite a valid layout', () => {
  assert.equal(finitePoint({x:NaN,y:2}),false);
  assert.equal(finitePoint(undefined),false);
  const before={a:{x:1,y:2}};
  assert.equal(positionChanges(before,[{id:'a',type:'position',position:{x:Infinity,y:2}}]),before);
});

test('Headers remain grabbable across viewport pan and zoom', () => {
  for (const zoom of [0.12,0.3,0.8,1,1.8]) for (const offset of [-900,0,250]) {
    const view={x:offset,y:offset/2,zoom}; const pane={width:600,height:620};
    for (const x of [-1e7,1e7]) for (const y of [-1e7,1e7]) {
      const p=keepHeaderVisible({x,y},view,pane,360);
      const sx=view.x+p.x*zoom, sy=view.y+p.y*zoom, width=360*zoom, grip=Math.min(width,140,pane.width-24);
      assert.ok(sx+width>=grip+8-1e-7);
      assert.ok(sx<=pane.width-grip-8+1e-7);
      assert.ok(sy>=64-1e-7 && sy<=pane.height-44+1e-7);
    }
  }
});

test('In-bounds movement keeps the requested coordinates', () => {
  const p={x:100,y:100};
  assert.deepEqual(keepHeaderVisible(p,{x:0,y:0,zoom:1},{width:800,height:600},360),p);
});

test('Docked inspector width is excluded from the drag bounds', () => {
  const p=keepHeaderVisible({x:900,y:100},{x:0,y:0,zoom:1},{width:590,height:620},360);
  assert.equal(p.x,442);
  assert.ok(p.x<590);
});

test('Selection and dimension events do not move or delete nodes', () => {
  const before={a:{x:10,y:20}};
  const after=positionChanges(before,[{id:'a',type:'select',selected:true},{id:'a',type:'dimensions'}]);
  assert.equal(after,before);
  assert.deepEqual(Object.keys(after),['a']);
});
