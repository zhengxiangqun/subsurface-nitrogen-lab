import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import katex from 'katex';
import {spatialEquations,legacySpatialEquations,managedSpatialEquations} from '../src/spatial_math.ts';
const fixture=JSON.parse(readFileSync(new URL('./notation-fixture.json',import.meta.url)));

test('All executable formula fixtures render fractions, powers and MathML offline',()=>{
 for(const formula of fixture){
  const html=katex.renderToString(formula.latex,{throwOnError:true,trust:false,strict:'ignore',output:'htmlAndMathml'});
  assert.ok(html.includes('class="katex"'),formula.source);
  assert.ok(html.includes('<math'),formula.source);
 }
 assert.ok(fixture.some(v=>v.latex.includes('\\frac')));
 assert.ok(fixture.some(v=>v.latex.includes('\\begin{cases}')));
});

test('All spatial solver structure equations render independently of editable rate expressions',()=>{
 for(const expression of [...Object.values(spatialEquations),...Object.values(legacySpatialEquations),...Object.values(managedSpatialEquations)])assert.ok(katex.renderToString(expression,{throwOnError:true,trust:false,strict:'ignore'}));
});
