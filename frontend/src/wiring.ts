import type { Definition, Graph } from './types';

/**  Shares the same expression dependencies as the actuator; call relationships are not inferred from parameter ownership .  */
export function boundaryInputs(def: Definition, graph: Graph, nodeIds: string[]) {
  const ids = new Set(nodeIds);
  return [...new Set(nodeIds.flatMap((id) => graph.dependencies[id]))].filter(
    (key) => !ids.has(graph.producers[key]),
  );
}

export function variableUse(def: Definition, graph: Graph, key: string) {
  const direct = def.nodes.flatMap((node) =>
    Object.entries(node.outputs)
      .filter(([output]) => graph.output_dependencies[output].includes(key))
      .map(([output, meta]) => ({ node, output, meta })),
  );
  const reached = new Set([key]);
  let changed = true;
  while (changed) {
    changed = false;
    for (const [output, inputs] of Object.entries(graph.output_dependencies)) {
      if (!reached.has(output) && inputs.some((input) => reached.has(input))) {
        reached.add(output);
        changed = true;
      }
    }
  }
  return {
    direct,
    reached,
    finals: def.models.flatMap((model) =>
      def.model_outputs[model.id]
        .filter((output) => reached.has(output))
        .map((output) => ({ model, output })),
    ),
    states: Object.entries(def.commits).filter(([, output]) => reached.has(output)),
  };
}

export function modelInputKeys(def: Definition, graph: Graph, model: string) {
  const ids = def.nodes.filter((node) => model === 'all' || node.model === model).map((n) => n.id);
  const used = boundaryInputs(def, graph, ids);
  //  The purpose directory retains parameters attributed to this model but actually invoked by other models; their true invocation locations are explicitly shown. . 
  return [
    ...new Set([
      ...used,
      ...Object.entries(def.parameters)
        .filter(([, p]) => model === 'all' || p.model === model)
        .map(([k]) => k),
    ]),
  ];
}
