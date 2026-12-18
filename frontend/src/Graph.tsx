import { useEffect, useMemo, useState, useRef } from 'react';
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Handle,
  Position,
  BaseEdge,
  getSmoothStepPath,
  useReactFlow,
  useUpdateNodeInternals,
  ReactFlowProvider,
  MarkerType,
  Panel,
  type Node,
  type Edge,
  type NodeProps,
  type EdgeProps,
  type Connection,
  type NodeChangeset,
} from '@xyflow/react';
import dagre from '@dagrejs/dagre';
import MathFormula from './MathFormula';
import type { Definition, Graph, Snapshot, Meta, Process } from './types';
import { boundaryInputs, modelInputKeys, variableUse } from './wiring';
import { finitePoint, keepHeaderVisible, positionChanges, type Point } from './layout';

export const colors: Record<string, string> = {
  water: '#56d6f2',
  nitrogen: '#f4bd71',
  carbon: '#bfa0ff',
  crop: '#83d7a5',
  gas: '#f198b6',
  forcing: '#a5b8ce',
  parameter: '#b9a0f0',
  state: '#b9cbdc',
  constant: '#a5b8ce',
};
export const number = (v: unknown) =>
  typeof v === 'number' && Number.isFinite(v)
    ? (Math.abs(v) < 1e-10 ? 0 : v).toLocaleString('zh-CN', {
        maximumFractionDigits: Math.abs(v) < 0.01 ? 7 : 4,
      })
    : ' To be calculated ';
type Row = { key: string; meta: Meta; value?: number };
type BoxData = Record<string, unknown> & {
  title: string;
  subtitle?: string;
  inputs: Row[];
  outputs: Row[];
  kind: string;
  model: string;
  function?: string;
  active?: boolean;
  last?: boolean;
  breakpoint?: boolean;
  index?: number;
  day?: number;
  process?: Process;
  selected?: boolean;
  history?: Record<string, number>[];
  live?: Record<string, { day: number; value: number }>;
  chip?: { nodes: Process[]; graph: Graph; snapshot: Snapshot };
  open?: (id: string) => void;
  inspectPin?: (key: string) => void;
  pinNotes?: Record<string, string>;
  autoPosition?: { x: number; y: number };
};
type BoxNode = Node<BoxData>;

function MiniChip({
  nodes,
  graph,
  snapshot,
}: {
  nodes: Process[];
  graph: Graph;
  snapshot: Snapshot;
}) {
  const map = new Map(
    nodes.map((n, i) => [n.id, { x: 18 + (i % 3) * 175, y: 18 + Math.floor(i / 3) * 82 }]),
  );
  const height = 36 + Math.ceil(nodes.length / 3) * 82;
  return (
    <svg
      className="chip-mini"
      viewBox={`0 0 555 ${height}`}
      role="img"
      aria-label=" Actual dependencies among internal modules "
    >
      {graph.edges
        .filter((e) => map.has(e.source) && map.has(e.target))
        .map((e, i) => {
          const a = map.get(e.source)!,
            b = map.get(e.target)!;
          return (
            <path
              key={i}
              d={`M${a.x + 152} ${a.y + 20}C${a.x + 175} ${a.y + 20},${b.x - 22} ${b.y + 20},${b.x} ${b.y + 20}`}
              stroke={colors[graph.variables[e.variable].kind || 'nitrogen']}
              fill="none"
              opacity=".35"
            />
          );
        })}
      {nodes.map((n) => {
        const p = map.get(n.id)!,
          tr = snapshot.trace[n.id],
          last = snapshot.last_node === n.id,
          key = Object.keys(n.outputs)[0],
          values = snapshot.history.map((r) => ({ day: r.day, v: r[key] }));
        if (tr && tr.day > (values.at(-1)?.day || 0))
          values.push({ day: tr.day, v: tr.outputs[key] });
        const valid = values.filter((r) => Number.isFinite(r.v)),
          lo = Math.min(0, ...valid.map((r) => r.v)),
          hi = Math.max(lo + 1e-9, ...valid.map((r) => r.v));
        return (
          <g key={n.id}>
            <rect
              x={p.x}
              y={p.y}
              width="152"
              height="64"
              rx="5"
              fill={last ? '#254759' : '#142737'}
              stroke={last ? '#9fe9ef' : '#536a7e'}
            />
            <text x={p.x + 8} y={p.y + 17} fontSize="11" fill="#dfebf4">
              {n.title.slice(0, 15)}
            </text>
            <text x={p.x + 8} y={p.y + 32} fontSize="9" fill="#a5bed0">
              {n.outputs[key].label} · {tr ? number(tr.outputs[key]) : ' To be calculated '}
            </text>
            <path
              d={valid
                .map(
                  (r, i) =>
                    `${i ? 'L' : 'M'}${p.x + 8 + ((r.day - 1) / Math.max(1, snapshot.total - 1)) * 136} ${p.y + 58 - ((r.v - lo) / (hi - lo)) * 20}`,
                )
                .join(' ')}
              stroke={colors[n.outputs[key].kind || 'nitrogen']}
              strokeWidth="1.5"
              fill="none"
            />
            <path d={`M${p.x + 8} ${p.y + 59}H${p.x + 144}`} stroke="#3d576b" strokeWidth=".6" />
          </g>
        );
      })}
    </svg>
  );
}

function Box({ data, id }: NodeProps<BoxNode>) {
  const [choice, setChoice] = useState('');
  const updateNodeInternals = useUpdateNodeInternals();
  const handles =
    data.inputs.map((r) => r.key).join('|') + '>' + data.outputs.map((r) => r.key).join('|');
  useEffect(() => {
    updateNodeInternals(id);
  }, [id, handles, updateNodeInternals]);
  const curveRow = data.outputs.find((r) => r.key === choice) || data.outputs[0],
    curveKey = curveRow?.key;
  const points = curveKey
    ? (data.history || [])
        .filter((r) => Number.isFinite(r[curveKey]))
        .map((r) => ({ day: r.day, value: r[curveKey] }))
    : [];
  const latest = curveKey ? data.live?.[curveKey] : null;
  if (latest && latest.day > (points.at(-1)?.day || 0)) points.push(latest);
  const low = Math.min(0, ...points.map((p) => p.value)),
    high = Math.max(low + 1e-9, ...points.map((p) => p.value)),
    total = data.chip?.snapshot.total || Math.max(1, data.history?.at(-1)?.day || latest?.day || 1);
  const path = points
    .map(
      (p, i) =>
        `${i ? 'L' : 'M'}${24 + ((p.day - 1) / Math.max(1, total - 1)) * 260} ${80 - ((p.value - low) / (high - low)) * 59}`,
    )
    .join(' ');
  return (
    <div
      className={`flow-box ${data.kind} ${data.last ? 'last' : ''} ${data.selected ? 'selected' : ''}`}
    >
      <div className="box-head">
        <span>
          {data.index != null ? `${data.index + 1}. ` : ''}
          {data.title}
        </span>
        {data.breakpoint && (
          <b className="break-dot" title=" Breakpoint ">
            ●
          </b>
        )}
        {data.kind === 'chip' && (
          <button className="nodrag" onClick={() => data.open?.(data.model)}>
             Expand 
          </button>
        )}
      </div>
      {data.subtitle && <div className="box-sub">{data.subtitle}</div>}
      {data.function && <div className="box-function">ƒ {data.function}</div>}
      {data.chip && <MiniChip {...data.chip} />}
      <div className="box-io">
        <div>
          {data.inputs.map((r) => (
            <div
              className="pin-row"
              key={r.key}
              title={`${r.meta.label} · ${r.key} · ${r.meta.unit}`}
            >
              <Handle
                type="target"
                id={r.key}
                position={Position.Left}
                style={{ background: colors[r.meta.kind || 'forcing'] }}
              />
              <button
                className="pin-label nodrag"
                onClick={(event) => {
                  event.stopPropagation();
                  data.inspectPin?.(r.key);
                }}
                aria-label={` View ${r.meta.label} functional connections `}
              >
                {r.meta.label}
              </button>
              <small>
                {number(r.value)} <i>{r.meta.unit}</i>
              </small>
            </div>
          ))}
        </div>
        <div>
          {data.outputs.map((r) => (
            <div
              className="pin-row out"
              key={r.key}
              title={`${r.meta.label} · ${r.key} · ${r.meta.unit}`}
            >
              {data.kind === 'input' && r.meta.kind === 'state' && (
                <Handle
                  type="target"
                  id={'commit:' + r.key}
                  position={Position.Left}
                  style={{ background: colors.state }}
                />
              )}
              <Handle
                type="source"
                id={r.key}
                position={Position.Right}
                style={{ background: colors[r.meta.kind || 'nitrogen'] }}
              />
              <button
                className="pin-label nodrag"
                onClick={(event) => {
                  event.stopPropagation();
                  data.inspectPin?.(r.key);
                }}
                aria-label={` View ${r.meta.label} functional connections `}
              >
                {r.meta.label}
              </button>
              <small>
                {number(r.value)} <i>{r.meta.unit}</i>
              </small>
              {data.pinNotes?.[r.key] && (
                <small className="pin-destination">→ {data.pinNotes[r.key]}</small>
              )}
            </div>
          ))}
        </div>
      </div>
      {(data.kind === 'process' || data.kind === 'chip') && curveRow && (
        <div className="embedded-scope nodrag nowheel" onClick={(e) => e.stopPropagation()}>
          <select
            className="nodrag"
            aria-label={`${data.title} Curve variable `}
            value={curveKey}
            onChange={(e) => setChoice(e.target.value)}
          >
            {data.outputs.map((r) => (
              <option key={r.key} value={r.key}>
                {r.meta.label} [{r.meta.unit}]
              </option>
            ))}
          </select>
          {curveRow.meta.expr&&<MathFormula source={curveRow.meta.expr} lhs={curveKey} compact details={false}/>}
          <svg
            viewBox="0 0 308 100"
            role="img"
            aria-label={`${data.title} Internal dynamic curves : ${curveRow.meta.label}`}
          >
            <path d="M24 17V80H290" fill="none" stroke="#4c6679" />
            <text x="28" y="14" fill="#b6d1de" fontSize="9">
              {number(high)} {curveRow.meta.unit}
            </text>
            <path
              d={path}
              fill="none"
              stroke={colors[curveRow.meta.kind || 'nitrogen']}
              strokeWidth="2"
            />
            {points.length > 0 && (
              <circle
                cx={24 + ((points.at(-1)!.day - 1) / Math.max(1, total - 1)) * 260}
                cy={80 - ((points.at(-1)!.value - low) / (high - low)) * 59}
                r="2.5"
                fill={colors[curveRow.meta.kind || 'nitrogen']}
              />
            )}
            <text x="26" y="95" fill="#acc5d5" fontSize="9">
               No. 1 day 
            </text>
            <text x="290" y="95" textAnchor="end" fill="#bdd9e6" fontSize="9">
              {latest ? ` No. ${latest.day} day  · ${number(latest.value)}` : ' Waiting for calculation '}
            </text>
          </svg>
        </div>
      )}
      {data.kind === 'process' && (
        <div className="box-footer">
          {data.day ? ` Calculated: Day  ${data.day}  day ` : ' Waiting for calculation '} ·  Double-Click to Edit Function 
        </div>
      )}
      {data.kind === 'chip' && (
        <div className="box-footer"> Input → Internal module → All outputs derive from actual functional dependencies </div>
      )}
      <span className="sr-only">{id}</span>
    </div>
  );
}

function DataEdge(props: EdgeProps) {
  const [path, labelX, labelY] = getSmoothStepPath({ ...props, borderRadius: 12 });
  const color = String(props.style?.stroke || '#91bccc'),
    running = Boolean(props.data?.running),
    delayed = Boolean(props.data?.delayed);
  return (
    <>
      <BaseEdge
        path={path}
        markerEnd={props.markerEnd}
        style={{
          stroke: color,
          strokeWidth: props.data?.highlight ? 2.8 : 1.6,
          opacity: props.data?.dim ? 0.12 : props.selected || props.data?.highlight ? 1 : 0.75,
          strokeDasharray: delayed ? '6 5' : undefined,
        }}
        interactionWidth={18}
      />
      <path
        d={path}
        className={`data-dots ${running ? 'moving' : ''}`}
        style={{ stroke: color, opacity: props.data?.dim ? 0.1 : 1 }}
      />
      <g
        transform={`translate(${labelX},${labelY})`}
        className="edge-label"
        opacity={props.data?.dim ? 0.12 : 1}
      >
        <rect x="-54" y="-9" width="108" height="18" rx="4" />
        <text textAnchor="middle" dominantBaseline="central">
          {String(props.label || '')}
        </text>
      </g>
    </>
  );
}
const nodeTypes = { box: Box },
  edgeTypes = { data: DataEdge };
type Props = {
  definition: Definition;
  graph: Graph;
  snapshot: Snapshot;
  model: string;
  selected: string | null;
  chain: boolean;
  onSelect: (id: string) => void;
  onEdit: (id: string) => void;
  onModel: (id: string) => void;
  onConnect: (c: Connection) => void;
  onLayout: (p: Record<string, { x: number; y: number }>) => void;
};

function Diagram(props: Props) {
  const { definition: def, graph, snapshot: s, model, selected, chain } = props;
  const flow = useReactFlow<BoxNode>();
  const flowRef = useRef(flow);
  flowRef.current = flow;
  const manualFocusRef = useRef<string | null>(null);
  const [pin, setPin] = useState<string | null>(null);
  const [catalogue, setCatalogue] = useState(false);
  const [pinOnly, setPinOnly] = useState(false);
  const routeRef = useRef<HTMLElement>(null);
  const surfaceRef = useRef<HTMLDivElement>(null);
  const draggingRef = useRef(false);
  const positionsRef = useRef<Record<string, Point>>({});
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const [lastMovedId, setLastMovedId] = useState<string | null>(null);
  const use = useMemo(() => (pin ? variableUse(def, graph, pin) : null), [def, graph, pin]);
  const choices = modelInputKeys(def, graph, model);
  const inspectPin = (key: string) => setPin(key);
  useEffect(() => {
    manualFocusRef.current = null;
    setPin(null);
    setCatalogue(false);
    setPinOnly(false);
  }, [model]);
  useEffect(() => {
    if (pin) routeRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [pin]);
  useEffect(() => {
    if (!pin || !use?.direct.some((r) => r.node.model === model)) setPinOnly(false);
  }, [pin, use, model]);
  const structure = useMemo(() => {
    const getValue = (key: string) =>
      graph.producers[key]
        ? s.trace[graph.producers[key]]?.outputs[key]
        : (s.values[key] ?? s.state[key] ?? def.parameters[key]?.value ?? s.driver[key]);
    const row = (key: string): Row => ({ key, meta: graph.variables[key], value: getValue(key) });
    const nodes: BoxNode[] = [],
      edges: Edge[] = [];
    const edge = (
      id: string,
      source: string,
      target: string,
      variable: string,
      targetHandle = variable,
    ) => {
      const meta = graph.variables[variable];
      edges.push({
        id,
        source,
        target,
        sourceHandle: variable,
        targetHandle,
        type: 'data',
        label: meta.label,
        style: { stroke: colors[meta.kind || 'nitrogen'] },
        data: {
          running: s.running,
          highlight: use?.reached.has(variable),
          dim: Boolean(use && !use.reached.has(variable)),
        },
        markerEnd: { type: MarkerType.ArrowClosed, color: colors[meta.kind || 'nitrogen'] },
        selectable: true,
      });
    };
    if (model === 'all') {
      def.models.forEach((m, i) => {
        const inner = def.nodes.filter((n) => n.model === m.id),
          inputKeys = boundaryInputs(
            def,
            graph,
            inner.map((n) => n.id),
          );
        const outputKeys = [
          ...new Set([
            ...def.model_outputs[m.id],
            ...Object.values(def.commits).filter((key) =>
              inner.some((n) => n.id === graph.producers[key]),
            ),
            ...graph.edges
              .filter(
                (e) =>
                  inner.some((n) => n.id === e.source) && !inner.some((n) => n.id === e.target),
              )
              .map((e) => e.variable),
          ]),
        ];
        //  Overview merges variable bundles across modules; internal diagrams still follow original computational dependencies . 
        const shownIn = inputKeys,
          shownOut = outputKeys;
        const inputs = shownIn.map(row),
          outputs = shownOut.map(row);
        nodes.push({
          id: 'chip-' + m.id,
          type: 'box',
          position: def.layout['chip-' + m.id] || { x: (i % 2) * 950, y: Math.floor(i / 2) * 1040 },
          data: {
            title: m.title,
            subtitle: m.reference + ' ·  Editable approximation ',
            kind: 'chip',
            model: m.id,
            inputs,
            outputs,
            history: s.history,
            live: Object.fromEntries(
              outputs.flatMap((r) => {
                const tr = s.trace[graph.producers[r.key]];
                return tr ? [[r.key, { day: tr.day, value: tr.outputs[r.key] }]] : [];
              }),
            ),
            chip: { nodes: inner, graph, snapshot: s },
            open: props.onModel,
          },
          style: { width: 650 },
        });
      });
      const seen = new Set<string>();
      graph.edges
        .filter((e) => e.source !== '__inputs')
        .forEach((e, i) => {
          const a = def.nodes.find((n) => n.id === e.source)!,
            b = def.nodes.find((n) => n.id === e.target)!;
          if (a.model === b.model) return;
          const source = nodes.find((n) => n.id === 'chip-' + a.model)!,
            target = nodes.find((n) => n.id === 'chip-' + b.model)!;
          if (
            !source.data.outputs.some((r) => r.key === e.variable) ||
            !target.data.inputs.some((r) => r.key === e.variable)
          )
            return;
          const key = `${a.model}-${b.model}-${e.variable}`;
          if (seen.has(key)) return;
          seen.add(key);
          edge('overview-' + i, source.id, target.id, e.variable);
        });
      let sourceY = 0;
      for (const category of ['forcing', 'parameter', 'state', 'constant']) {
        const keys = [
          ...new Set(
            graph.edges
              .filter(
                (e) => e.source === '__inputs' && graph.variables[e.variable].kind === category,
              )
              .map((e) => e.variable),
          ),
        ];
        if (!keys.length) continue;
        const id = 'input-system-' + category;
        nodes.push({
          id,
          type: 'box',
          position: def.layout[id] || { x: -560, y: sourceY },
          style: { width: 320 },
          data: {
            title:
              {
                forcing: ' Whole-system driving inputs ',
                parameter: ' Whole-system parameters ',
                state: ' Previous day’s state feedback ',
                constant: ' System constant ',
              }[category] || category,
            kind: 'input',
            model: 'all',
            inputs: [],
            outputs: keys.map(row),
          },
        });
        sourceY += 90 + keys.length * 70;
        const connected = new Set<string>();
        graph.edges
          .filter((e) => e.source === '__inputs' && keys.includes(e.variable))
          .forEach((e) => {
            const target = def.nodes.find((n) => n.id === e.target)!;
            const tag = `${target.model}-${e.variable}`;
            if (!connected.has(tag)) {
              edge('system-' + tag, id, 'chip-' + target.model, e.variable);
              connected.add(tag);
            }
          });
      }
      for (const [stateKey, variable] of Object.entries(def.commits)) {
        const sourceModel = def.nodes.find((n) => n.id === graph.producers[variable])?.model;
        if (
          !sourceModel ||
          !nodes.some(
            (n) => n.id === 'input-system-state' && n.data.outputs.some((r) => r.key === stateKey),
          )
        )
          continue;
        edge(
          'system-feedback-' + stateKey,
          'chip-' + sourceModel,
          'input-system-state',
          variable,
          'commit:' + stateKey,
        );
        edges.at(-1)!.data = {
          running: s.running,
          delayed: true,
          highlight: use?.reached.has(variable),
          dim: Boolean(use && !use.reached.has(variable)),
        };
      }
    } else {
      let inner = def.nodes.filter((n) => n.model === model);
      const directIds =
        use?.direct.filter((r) => r.node.model === model).map((r) => r.node.id) || [];
      if (pinOnly && directIds.length)
        inner = inner.filter(
          (n) => directIds.includes(n.id) || (pin && n.id === graph.producers[pin]),
        );
      if (chain && selected && inner.some((n) => n.id === selected)) {
        const include = new Set([
          selected,
          ...graph.edges.filter((e) => e.target === selected).map((e) => e.source),
          ...graph.edges.filter((e) => e.source === selected).map((e) => e.target),
        ]);
        inner = inner.filter((n) => include.has(n.id));
      }
      const ids = new Set(inner.map((n) => n.id)),
        inputs = boundaryInputs(
          def,
          graph,
          inner.map((n) => n.id),
        );
      const inputId = (category: string) => 'input-' + model + '-' + category;
      const categories = ['forcing', 'parameter', 'state', 'external', 'constant'];
      for (const category of categories) {
        const keys = inputs.filter((v) => {
          const k = graph.variables[v].kind;
          return category === 'external'
            ? Boolean(graph.producers[v])
            : !graph.producers[v] && k === category;
        });
        if (!keys.length) continue;
        const titles: Record<string, string> = {
          forcing: ' Import data  /  Daily driver ',
          parameter: ' Model parameters ',
          state: ' Previous day’s state  /  Feedback ',
          external: ' Computational outputs from other models ',
          constant: ' Constant  /  Initial budget ',
        };
        nodes.push({
          id: inputId(category),
          type: 'box',
          position: { x: 0, y: 0 },
          data: {
            title: titles[category],
            kind: 'input',
            model,
            inputs: [],
            outputs: keys.map(row),
          },
          style: { width: 260 },
        });
      }
      for (const n of inner) {
        const trace = s.trace[n.id];
        nodes.push({
          id: n.id,
          type: 'box',
          position: { x: 0, y: 0 },
          data: {
            title: n.title,
            subtitle: n.id+(n.time_domain==='septic_substep'?' · dt · '+(s.trace[n.id]?.substep??'—')+'/'+(s.subdaily?.total_substeps??'—'):''),
            kind: 'process',
            model: n.model,
            function: n.function,
            inputs: graph.dependencies[n.id].map((k) => ({
              ...row(k),
              value: trace?.inputs[k] ?? getValue(k),
            })),
            outputs: Object.keys(n.outputs).map((k) => ({ ...row(k), value: trace?.outputs[k] })),
            history: s.history,
            live: trace && n.time_domain!=='septic_substep'
              ? Object.fromEntries(
                  Object.entries(trace.outputs).map(([key, value]) => [
                    key,
                    { day: trace.day, value },
                  ]),
                )
              : {},
            day: trace?.day,
            index: graph.order.indexOf(n.id),
            last: s.last_node === n.id,
            active: s.next_node === n.id,
            breakpoint: s.breakpoints.includes(n.id),
            selected: selected === n.id,
            process: n,
          },
          style: { width: 360 },
        });
      }
      for (const n of inner)
        for (const variable of graph.dependencies[n.id]) {
          const producer = graph.producers[variable];
          let source = producer;
          if (!ids.has(producer)) {
            const category = producer ? 'external' : graph.variables[variable].kind;
            source = inputId(category || 'constant');
          }
          edge(source + '-' + n.id + '-' + variable, source, n.id, variable);
        }
      const outs = [
        ...new Set([
          ...def.model_outputs[model].filter((v) => ids.has(graph.producers[v])),
          ...graph.edges
            .filter((e) => ids.has(e.source) && !ids.has(e.target))
            .map((e) => e.variable),
        ]),
      ];
      if (outs.length) {
        nodes.push({
          id: 'output-' + model,
          type: 'box',
          position: { x: 0, y: 0 },
          data: {
            title: pinOnly || chain ? ' Current subgraph output  /  Downstream function interface ' : ' Model output pin  /  Final source ',
            kind: 'output',
            model,
            inputs: outs.map(row),
            outputs: [],
          },
          style: { width: 270 },
        });
        for (const key of outs) edge('out-' + key, graph.producers[key], 'output-' + model, key);
      }
      const dg = new dagre.graphlib.Graph();
      dg.setDefaultEdgeLabel(() => ({}));
      dg.setGraph({ rankdir: 'LR', nodesep: 35, ranksep: 120, marginx: 45, marginy: 45 });
      for (const n of nodes) {
        const count = Math.max(n.data.inputs.length, n.data.outputs.length);
        dg.setNode(n.id, {
          width: Number(n.style?.width || 360),
          height:
            (n.data.kind === 'process' ? 270 : 110) + count * (n.data.kind === 'input' ? 72 : 43),
        });
      }
      for (const e of edges) dg.setEdge(e.source, e.target);
      dagre.layout(dg);
      for (const n of nodes) {
        const p = dg.node(n.id);
        n.data.autoPosition = { x: p.x - p.width / 2, y: p.y - p.height / 2 };
        n.position = pinOnly ? n.data.autoPosition : def.layout[n.id] || n.data.autoPosition;
      }
      for (const [stateKey, variable] of Object.entries(def.commits)) {
        const producer = graph.producers[variable];
        if (ids.has(producer) && inputs.includes(stateKey)) {
          const meta = graph.variables[variable];
          edges.push({
            id: 'feedback-' + stateKey,
            source: producer,
            target: inputId('state'),
            sourceHandle: variable,
            targetHandle: 'commit:' + stateKey,
            type: 'data',
            label: ' Next day  · ' + def.states[stateKey].label,
            style: { stroke: colors[meta.kind || 'state'] },
            data: { running: s.running, delayed: true },
            markerEnd: { type: MarkerType.ArrowClosed, color: colors.state },
          });
        }
      }
    }
    for (const n of nodes) {
      n.dragHandle = '.box-head';
      n.data.inspectPin = inspectPin;
      if (n.data.kind === 'input')
        n.data.pinNotes = Object.fromEntries(
          n.data.outputs.map((r) => [
            r.key,
            [
              ...new Set(
                def.nodes
                  .filter(
                    (node) =>
                      (model === 'all' || node.model === model) &&
                      graph.dependencies[node.id].includes(r.key),
                  )
                  .map((node) => node.title),
              ),
            ].join(', '),
          ]),
        );
    }
    return { nodes, edges };
  }, [def, graph, s, model, selected, chain, props.onModel, use, pinOnly]);
  const [positions, setPositions] = useState<Record<string, { x: number; y: number }>>({});
  useEffect(() => {
    positionsRef.current = {};
    setPositions({});
    const timer = setTimeout(() => {
      const focus =
        manualFocusRef.current || (selected && model !== 'all' && chain ? selected : null);
      return flowRef.current.fitView({
        nodes: focus ? [{ id: focus }] : undefined,
        padding: 0.15,
        maxZoom: 0.9,
        duration: 250,
      });
    }, 80);
    return () => clearTimeout(timer);
  }, [model, chain, def.nodes.length, chain ? selected : null, pinOnly, pinOnly ? pin : null]);
  useEffect(() => {
    const element = surfaceRef.current;
    if (!element) return;
    let timer: ReturnType<typeof setTimeout>;
    const observer = new ResizeObserver(() => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (draggingRef.current) return;
        const focus = manualFocusRef.current || (selected && model !== 'all' ? selected : null);
        const exists = focus && flowRef.current.getNodes().some((n) => n.id === focus);
        void flowRef.current.fitView({
          nodes: exists ? [{ id: focus! }] : undefined,
          padding: 0.15,
          maxZoom: 0.9,
          duration: 200,
        });
      }, 100);
    });
    observer.observe(element);
    return () => {
      observer.disconnect();
      clearTimeout(timer);
    };
  }, [model, selected]);
  const rendered = structure.nodes.map((n) => ({
    ...n,
    position: positions[n.id] || n.position,
    dragging: n.id === draggingId,
    zIndex: n.id === draggingId ? 1000 : n.id === lastMovedId ? 900 : n.id === selected ? 800 : 0,
  }));
  const boundedPosition = (point: Point, id: string) => {
    const pane = surfaceRef.current?.getBoundingClientRect();
    const node = structure.nodes.find((n) => n.id === id);
    return pane
      ? keepHeaderVisible(point, flow.getViewport(), pane, Number(node?.style?.width || 360))
      : point;
  };
  const changes = (updates: NodeChangeset<BoxNode>) => {
    const next = positionChanges(positionsRef.current, updates, boundedPosition);
    if (next !== positionsRef.current) {
      positionsRef.current = next;
      setPositions(next);
    }
  };
  const catalogueKeys = [...new Set([...choices, ...def.input_fields.map((f) => f.key)])];
  const modelTitle = (id: string) => def.models.find((m) => m.id === id)?.title || id;
  return (
    <div className="circuit-workspace">
      <div className="wiring-toolbar">
        <label>
           Input  /  Parameter Purpose 
          <select
            aria-label=" Trace inputs or parameters "
            value={pin || ''}
            onChange={(e) => setPin(e.target.value || null)}
          >
            <option value=""> Select pin to view the actually invoked function …</option>
            {[...new Set([...catalogueKeys, ...(pin ? [pin] : [])])].map((key) => (
              <option value={key} key={key}>
                {graph.variables[key].label} · {key}
              </option>
            ))}
          </select>
        </label>
        <button aria-expanded={catalogue} onClick={() => setCatalogue(!catalogue)}>
           Full mapping of inputs and parameters 
        </button>
        <label>
          <input
            type="checkbox"
            checked={pinOnly}
            disabled={model === 'all' || !use?.direct.some((r) => r.node.model === model)}
            onChange={(e) => setPinOnly(e.target.checked)}
          />
           View only direct calls to this pin 
        </label>
        <span> Only inputs actually referenced by the current function are drawn in the graph; click a pin name to view its formula and destinations . </span>
      </div>
      {catalogue && (
        <div className="wiring-catalogue" role="region" aria-label=" Table of actual uses of input parameters ">
          <table>
            <thead>
              <tr>
                <th> Input  /  Parameters </th>
                <th> Actual function call (click to trace) ) </th>
              </tr>
            </thead>
            <tbody>
              {catalogueKeys.map((key) => {
                const nodes = [
                  ...new Map(
                    variableUse(def, graph, key).direct.map((r) => [r.node.id, r.node]),
                  ).values(),
                ];
                return (
                  <tr key={key}>
                    <td>
                      <button onClick={() => setPin(key)}>{graph.variables[key].label}</button>
                      <small>{key}</small>
                    </td>
                    <td>
                      {nodes.length ? (
                        nodes.map((n) => (
                          <button
                            key={n.id}
                            onClick={() => {
                              setPin(key);
                            }}
                          >
                            {modelTitle(n.model)} → {n.title}
                          </button>
                        ))
                      ) : (
                        <strong className="connection-warning"> No actual formula connected yet </strong>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {pin && use && (
        <section ref={routeRef} className="pin-usage" aria-label=" Pin calculation path ">
          <div className="section-title">
            <strong>
              {graph.variables[pin].label} · {pin}
            </strong>
            <button onClick={() => setPin(null)}> Disable pin tracing </button>
          </div>
          <p>
            {graph.variables[pin].unit} ·  Current value {' '}
            {number(
              graph.producers[pin]
                ? s.trace[graph.producers[pin]]?.outputs[pin]
                : (s.values[pin] ?? s.state[pin] ?? def.parameters[pin]?.value ?? s.driver[pin]),
            )}
            .  Bright line indicates this variable and its subsequent computational path . 
          </p>
          {model !== 'all' && !use.direct.some((r) => r.node.model === model) && (
            <p className="connection-note">
               This pin is not directly read by the current model. Actual call location is as follows; click the function to navigate to the corresponding model . 
            </p>
          )}
          {!use.direct.length && (
            <p>
              {graph.producers[pin]
                ? ' This variable is a computed result or final observational output . '
                : ' This pin is not used by any formula and cannot serve as a connected input . '}
            </p>
          )}
          <div className="pin-route-grid">
            {use.direct.map(({ node, output, meta }) => (
              <article key={output}>
                <button onClick={() => props.onSelect(node.id)}>
                  {modelTitle(node.model)} → {node.title}
                </button>
                <p>
                  {pin} → {meta.label} ({output})
                </p>
                {meta.expr&&<MathFormula source={meta.expr} lhs={output}/>}
                <small>{node.description}</small>
              </article>
            ))}
          </div>
          <details>
            <summary>
               Continues to affect  {use.finals.length}  Model outputs , {use.states.length}  Next-day states 
            </summary>
            <p>
              {use.finals
                .map(({ model: m, output }) => `${m.title}: ${graph.variables[output].label}`)
                .join('; ') || ' No subsequent model outputs '}
            </p>
            <p>
              {use.states
                .map(
                  ([state, output]) =>
                    `${graph.variables[output].label} →  Next day ${def.states[state].label}`,
                )
                .join('; ')}
            </p>
          </details>
        </section>
      )}
      <div className="circuit-surface" ref={surfaceRef}>
        <ReactFlow<BoxNode>
          nodes={rendered}
          edges={structure.edges}
          nodeTypes={nodeTypes}
          edgeTypes={edgeTypes}
          onNodesChange={changes}
          onNodeDragStart={(_, n) => {
            draggingRef.current = true;
            setDraggingId(n.id);
          }}
          onNodeDragStop={(_, n) => {
            draggingRef.current = false;
            setDraggingId(null);
            setLastMovedId(n.id);
            const point = finitePoint(n.position)
              ? boundedPosition(n.position, n.id)
              : positionsRef.current[n.id];
            if (!finitePoint(point)) return;
            positionsRef.current = { ...positionsRef.current, [n.id]: point };
            setPositions(positionsRef.current);
            props.onLayout({ [n.id]: point });
          }}
          autoPanOnNodeDrag={false}
          nodeDragThreshold={4}
          onConnect={props.onConnect}
          onNodeClick={(_, n) => {
            if (n.data.kind === 'process') props.onSelect(n.id);
            else if (n.data.kind === 'chip') props.onModel(n.data.model);
          }}
          onNodeDoubleClick={(_, n) => {
            if (n.data.kind === 'chip') props.onModel(n.data.model);
            else if (n.data.kind === 'process') props.onEdit(n.id);
          }}
          deleteKeyCode={null}
          minZoom={0.03}
          maxZoom={1.8}
          connectionLineStyle={{ stroke: '#afe8ef', strokeWidth: 2 }}
          defaultEdgeOptions={{ type: 'data' }}
          proOptions={{ hideAttribution: false }}
          aria-label=" Editable actual computational dependency graph of the model "
        >
          <Background gap={22} color="#294253" />
          <Controls showInteractive={false} />
          <Panel position="top-right">
            {model === 'all' && (
              <select
                aria-label=" Locate model chip "
                defaultValue=""
                onChange={(event) => {
                  if (!event.target.value) return;
                  const id = 'chip-' + event.target.value;
                  manualFocusRef.current = id;
                  event.target.value = '';
                  setLastMovedId(id);
                  void flow.fitView({
                    nodes: [{ id }],
                    padding: 0.15,
                    maxZoom: 0.9,
                    duration: 200,
                  });
                }}
              >
                <option value=""> Zoom in to locate model chip. …</option>
                {def.models.map((m) => (
                  <option value={m.id} key={m.id}>
                    {m.title}
                  </option>
                ))}
              </select>
            )}
            <button
              onClick={() => {
                const next = Object.fromEntries(
                  structure.nodes.map((n) => [n.id, n.data.autoPosition || n.position]),
                );
                positionsRef.current = next;
                setPositions(next);
                props.onLayout(next);
                setTimeout(
                  () => void flow.fitView({ padding: 0.12, maxZoom: 0.9, duration: 250 }),
                  100,
                );
              }}
            >
               Auto-arrange this view 
            </button>
            {pin && (
              <button
                onClick={() =>
                  void flow.fitView({
                    nodes: rendered
                      .filter(
                        (n) =>
                          n.data.inputs.some((r) => r.key === pin) ||
                          n.data.outputs.some((r) => r.key === pin),
                      )
                      .map((n) => ({ id: n.id })),
                    padding: 0.15,
                    maxZoom: 0.9,
                    duration: 250,
                  })
                }
              >
                 Locate connections in the diagram 
              </button>
            )}
            <button
              onClick={() => {
                manualFocusRef.current = null;
                void flow.fitView({ padding: 0.1, maxZoom: 0.9, duration: 250 });
              }}
            >
               View full diagram 
            </button>
            <button
              disabled={!selected || model === 'all'}
              onClick={() =>
                void flow.fitView({
                  nodes: [{ id: selected! }],
                  padding: 0.45,
                  maxZoom: 1,
                  duration: 250,
                })
              }
            >
               Zoom in on selected module. 
            </button>
          </Panel>
          <MiniMap pannable zoomable nodeColor={(n) => (n.type === 'box' ? '#49748b' : '#789')} />
        </ReactFlow>
      </div>
    </div>
  );
}
export default function ModelGraph(props: Props) {
  return (
    <ReactFlowProvider>
      <Diagram {...props} />
    </ReactFlowProvider>
  );
}
