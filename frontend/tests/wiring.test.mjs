import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { boundaryInputs, modelInputKeys, variableUse } from '../src/wiring.ts';

const { definition: def, graph } = JSON.parse(readFileSync(new URL('./wiring-fixture.json', import.meta.url)));

test('Every model input pin is consumed by an actual internal expression', () => {
  for (const model of def.models) {
    const ids = def.nodes.filter((n) => n.model === model.id).map((n) => n.id);
    const inputs = boundaryInputs(def, graph, ids);
    for (const key of inputs) {
      assert.ok(ids.some((id) => graph.dependencies[id].includes(key)), `${model.id}.${key}`);
      assert.ok(!ids.includes(graph.producers[key]));
    }
    for (const id of ids) for (const key of graph.dependencies[id]) {
      if (!ids.includes(graph.producers[key])) assert.ok(inputs.includes(key));
    }
  }
});

test('Water forcing pins exclude unused TN and COD fields', () => {
  const ids = def.nodes.filter((n) => n.model === 'hydrus').map((n) => n.id);
  const actual = boundaryInputs(def, graph, ids).filter((key) => graph.variables[key].kind === 'forcing');
  assert.deepEqual(actual.sort(), ['pet_mm', 'rain_mm']);
});

test('Area is traced to its actual mixing and crop-demand functions', () => {
  const use = variableUse(def, graph, 'p_area');
  assert.deepEqual([...new Set(use.direct.map((r) => r.node.id))].sort(), ['crop_demand', 'effluent']);
  assert.ok(modelInputKeys(def, graph, 'hydrus').includes('p_area'));
  assert.ok(use.finals.some((r) => r.output === 'bottom_drain'));
});

test('Raw TN enters mass conversion before downstream soil reactions', () => {
  const use = variableUse(def, graph, 'tn_mg_l');
  assert.deepEqual([...new Set(use.direct.map((r) => r.node.id))], ['source']);
  assert.ok(use.reached.has('soil_nh_in'));
  assert.ok(use.finals.some((r) => r.output === 'leach_day'));
  assert.ok(use.states.some(([key]) => key === 'st_soil_no'));
});

test('All 45 parameters have real expression consumers', () => {
  for (const key of Object.keys(def.parameters)) {
    const use = variableUse(def, graph, key);
    assert.ok(use.direct.length, key);
    for (const row of use.direct) assert.ok(graph.output_dependencies[row.output].includes(key));
    assert.ok(use.finals.length || use.states.length, key);
  }
});

test('Editing an expression updates its consumers from actual dependencies', () => {
  const changed = structuredClone(graph);
  changed.output_dependencies.hydrolyzed_1 = changed.output_dependencies.hydrolyzed_1.map((key) => key === 'p_hydrolysis' ? 'p_cod_decay' : key);
  const after = variableUse(def, changed, 'p_cod_decay');
  assert.ok(after.direct.some((r) => r.output === 'hydrolyzed_1'));
  assert.ok(!variableUse(def, changed, 'p_hydrolysis').direct.some((r) => r.output === 'hydrolyzed_1'));
});
