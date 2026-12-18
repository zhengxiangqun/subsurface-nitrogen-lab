import {dailyObservation} from './observations';
import { useCallback, useEffect, useRef, useState } from 'react';
import type { Connection } from '@xyflow/react';
import ModelGraph, { number, colors } from './Graph';
import Scene from './Scene';
import PlantCalendar from './PlantCalendar';
import ManagementView from './ManagementView';
import SepticView from './SepticView';
import SubdailyMonitor from './SubdailyMonitor';
import DriverEntry from './DriverEntry';
import DriverPorts from './DriverPorts';
import CaseImport from './CaseImport';
import ResultsExport from './ResultsExport';
import type {ExportCapture} from './ResultsExport';
import type {CasePreview} from './CaseImport';
import FormulaCatalogue from './FormulaCatalogue';
import MathFormula,{MathProvider} from './MathFormula';
import {spatialUnits,spatialNames} from './spatial_math';
import SpatialView from './SpatialView';
import './spatial.css';
import type {
  Bootstrap,
  Definition,
  ImportPreview,
  Mapping,
  Process,
  Snapshot,
  ModelInfo,
  IsolationSpec,
  IsolationResult,
} from './types';

const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v));
const blank: Process = {
  id: '',
  model: 'dndc',
  title: ' New Process Module ',
  function: ' Custom function ',
  description: '',
  principle: ' A user-defined mathematical relationship from input to output; after adding a new relationship, specify the underlying mechanism, assumptions, and parameter meanings. . ',
  outputs: {},
};

function Curve({
  rows,
  variable,
  label,
  unit,
  kind,
}: {
  rows: Record<string, number>[];
  variable: string;
  label: string;
  unit: string;
  kind?: string;
}) {
  const values = rows.filter((r) => Number.isFinite(r[variable])),
    low = Math.min(0, ...values.map((r) => r[variable])),
    high = Math.max(low + 1e-9, ...values.map((r) => r[variable])),
    end = Math.max(1, rows.at(-1)?.day || 1);
  const x = (d: number) => 45 + ((d - 1) / Math.max(1, end - 1)) * 440,
    y = (v: number) => 145 - ((v - low) / (high - low)) * 115;
  return (
    <div className="curve">
      <div className="section-title">
        <strong>{label}</strong>
        <span>{unit}</span>
      </div>
      <svg viewBox="0 0 510 180" role="img" aria-label={`${label} Daily variation, unit ${unit}`}>
        <path d="M45 22V145H490" fill="none" stroke="#486171" />
        {[0, 0.5, 1].map((t) => (
          <g key={t}>
            <path d={`M45 ${145 - t * 115}H490`} stroke="#304354" />
            <text x="1" y={149 - t * 115} fontSize="10" fill="#a1b8ca">
              {number(low + t * (high - low))}
            </text>
          </g>
        ))}
        <path
          d={values.map((r, i) => `${i ? 'L' : 'M'}${x(r.day)} ${y(r[variable])}`).join(' ')}
          fill="none"
          stroke={colors[kind || 'nitrogen']}
          strokeWidth="2.5"
        />
        {values.length > 0 && (
          <circle
            cx={x(values.at(-1)!.day)}
            cy={y(values.at(-1)![variable])}
            r="3"
            fill={colors[kind || 'nitrogen']}
          />
        )}
        <text x="45" y="169" fontSize="11" fill="#b4c5d2">
           No. 1 day 
        </text>
        <text x="490" y="169" textAnchor="end" fontSize="11" fill="#b4c5d2">
           No. {end} day 
        </text>
      </svg>
    </div>
  );
}

export default function App() {
  const [boot, setBoot] = useState<Bootstrap | null>(null),
    [snap, setSnap] = useState<Snapshot | null>(null),
    [error, setError] = useState(''),
    [notice, setNotice] = useState('');
  const [model, setModel] = useState('all'),
    [selected, setSelected] = useState<string | null>(null),
    [chain, setChain] = useState(false),
    [tab, setTab] = useState('process');
  const [editor, setEditor] = useState<Process | null>(null),
    [restart, setRestart] = useState('current'),
    [parameterDraft, setParameterDraft] = useState<Definition | null>(null);
  const [importer, setImporter] = useState<ImportPreview | null>(null),
    [mapping, setMapping] = useState<Mapping>({}),
    [importMode, setImportMode] = useState('replace');
  const [modal, setModal] = useState<
      'resultsExport' | 'caseImport' | 'driverEntry' | 'data' | 'add' | 'definition' | 'input' | 'connections' | 'isolate' | 'parameter' | null
    >(null),
    [definitionText, setDefinitionText] = useState('');
  const [newTemplate, setNewTemplate] = useState('decay'),
    [newTitle, setNewTitle] = useState(' Add first-order reaction '),
    [newA, setNewA] = useState('org_pool'),
    [newB, setNewB] = useState('p_mineral_rate');
  const [rewire, setRewire] = useState<Connection | null>(null),
    [plotVar, setPlotVar] = useState('cum_crop'),
    [busy, setBusy] = useState(false);
  const [theoryDraft, setTheoryDraft] = useState<ModelInfo | null>(null);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [newParameter, setNewParameter] = useState({
    key: 'p_custom_rate',
    label: ' Custom reaction constant ',
    unit: '1/d',
    value: 0.1,
    min: 0,
    max: 5,
  });
  const [view, setView] = useState(location.hash === '#septic' ? 'septic' : location.hash === '#management' ? 'management' : location.hash === '#plants' ? 'plants' : location.hash === '#scene' ? 'scene' : location.hash === '#design' ? 'design' : 'spatial');
  const [isolate, setIsolate] = useState<IsolationSpec | null>(null),
    [isolateValues, setIsolateValues] = useState<Record<string, number | ''>>({}),
    [isolateResult, setIsolateResult] = useState<IsolationResult | null>(null);
  const fileRef = useRef<HTMLInputElement>(null),
    revisionRef = useRef(0);
  const layoutSaveRef = useRef<Promise<unknown>>(Promise.resolve());
  const api = useCallback(
    async <T,>(path: string, body?: unknown): Promise<T> => {
      const response = await fetch('/api/' + path, {
        method: body === undefined ? 'GET' : 'POST',
        headers:
          body === undefined
            ? {}
            : { 'Content-Type': 'application/json', 'X-Workbench-Token': boot?.token || '' },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      const data = await response.json();
      if (!response.ok) throw Error(data.error || data.detail || ' Request failed ');
      return data as T;
    },
    [boot?.token],
  );
  const accept = (b: Bootstrap) => {
    setBoot(b);
    setSnap(b.snapshot);
    revisionRef.current = b.snapshot.revision;
  };
  const act = async (fn: () => Promise<void>) => {
    setError('');
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      setError(String(e instanceof Error ? e.message : e));
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    fetch('/api/bootstrap')
      .then((r) => r.json())
      .then(accept)
      .catch((e) => setError(' Cannot connect to local machine Python Calculation service : ' + e));
  }, []);
  useEffect(() => {
    if (!boot) return;
    let done = false;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const s = await api<Snapshot>('snapshot');
        if (!done) {
          setSnap(s);
          setError((previous) => (previous.startsWith(' Calculation service connection interrupted ') ? '' : previous));
          if (s.revision !== revisionRef.current) accept(await api<Bootstrap>('bootstrap'));
        }
      } catch (e) {
        if (!done) setError(' Calculation service connection interrupted : ' + String(e));
      } finally {
        if (!done) timer = setTimeout(poll, 400);
      }
    };
    timer = setTimeout(poll, 400);
    return () => {
      done = true;
      clearTimeout(timer);
    };
  }, [boot?.token, api]);
  const control = async (action: string, value?: unknown) => {
    setSnap(await api<Snapshot>('control', { action, value }));
  };
  const switchView = (next: string) => {
    setView(next);
    history.replaceState(null, '', '#' + next);
  };
  const openIsolation = async (kind: 'model' | 'node', id: string) => {
    await control('pause');
    const spec = await api<IsolationSpec>(`isolate/spec?kind=${kind}&id=${encodeURIComponent(id)}`);
    setIsolate(spec);
    setIsolateValues(Object.fromEntries(spec.inputs.map((f) => [f.key, f.value ?? ''])));
    setIsolateResult(null);
    setModal('isolate');
  };
  const apply = async (d: Definition, mode = restart, resume = false) => {
    const b = await api<Bootstrap>('definition', {
      definition: d,
      restart: mode,
      revision: boot?.snapshot.revision,
    });
    accept(b);
    setEditor(null);
    setParameterDraft(null);
    setModal(null);
    setNotice(
      ` Revision  ${b.snapshot.revision}  Applied ; ${mode === 'all' ? ' Recalculate from day one ' : ' Recalculate from current day (retain completed days) '}. `,
    );
    if (resume && b.graph.connection_check.ready)
      setSnap(await api<Snapshot>('control', { action: 'run' }));
  };
  const openEdit = useCallback(
    (id: string) => {
      if (!boot) return;
      setSelected(id);
      setEditor(clone(boot.definition.nodes.find((n) => n.id === id)!));
      setTab('process');
      setDetailsOpen(true);
      void control('pause');
    },
    [boot],
  );
  const changeModel = useCallback((id: string) => {
    setModel(id);
    setChain(false);
    setTab('theory');
    setTheoryDraft(null);
    setDetailsOpen(true);
  }, []);
  if (!boot || !snap)
    return (
      <div className="loading">
        <h1> Domestic nitrogen simulation  ·  Graphical modeling workspace </h1>
        <p>{error || ' Connecting to local host Python Calculation kernel …'}</p>
      </div>
    );
  const def = boot.definition,
    graph = boot.graph;
  const selectedNode =
    def.nodes.find((n) => n.id === selected) ||
    def.nodes.find((n) => n.id === snap.last_node) ||
    null;
  const trace = selectedNode ? snap.trace[selectedNode.id] : null;
  const theoryModel = def.models.find(
    (m) => m.id === (model === 'all' ? selectedNode?.model || 'adm1' : model),
  )!;
  const variableMeta = graph.variables[plotVar];
  const sourceValue = (key: string) =>
    graph.producers[key]
      ? dailyObservation(graph,snap,key).value
      : (snap.values[key] ?? snap.state[key] ?? def.parameters[key]?.value);
  const plotTrace = snap.trace[graph.producers[plotVar]],
    plotRows =
      plotTrace && !graph.variables[plotVar]?.aggregation && plotTrace.day > (snap.history.at(-1)?.day || 0)
        ? [...snap.history, { day: plotTrace.day, [plotVar]: plotTrace.outputs[plotVar] }]
        : snap.history;
  const saveNode = async (resume = false) => {
    if (!editor) return;
    const d = clone(def),
      i = d.nodes.findIndex((n) => n.id === editor.id);
    d.nodes[i] = editor;
    await apply(d, restart, resume);
  };
  const removeNode = async () => {
    if (!selectedNode) return;
    const d = clone(def);
    d.nodes = d.nodes.filter((n) => n.id !== selectedNode.id);
    for (const key of Object.keys(d.model_outputs))
      d.model_outputs[key] = d.model_outputs[key].filter((v) => !selectedNode.outputs[v]);
    await apply(d);
    setSelected(null);
  };
  const pendingBreak = selectedNode && snap.breakpoints.includes(selectedNode.id);
  const onConnection = (c: Connection) => {
    setRewire(c);
    void control('pause');
  };
  const applyConnection = async (resume = false) => {
    if (!rewire?.sourceHandle || !rewire.targetHandle) return;
    const src = rewire.sourceHandle,
      target = rewire.targetHandle,
      d = clone(def),
      targetKey = target.startsWith('commit:') ? target.slice(7) : target;
    if (graph.variables[src]?.unit !== graph.variables[targetKey]?.unit)
      throw Error(
        ` Unit inconsistency : ${graph.variables[src]?.unit} → ${graph.variables[targetKey]?.unit}.  Please add a conversion module and connect it . `,
      );
    if (target.startsWith('commit:')) {
      d.commits[targetKey] = src;
    } else if (rewire.target.startsWith('output-')) {
      const m = rewire.target.slice(7);
      d.model_outputs[m] = d.model_outputs[m].map((v) => (v === target ? src : v));
    } else {
      const nodes = rewire.target.startsWith('chip-')
        ? d.nodes.filter((n) => n.model === rewire.target.slice(5))
        : d.nodes.filter((n) => n.id === rewire.target);
      if (!nodes.length) throw Error(' objective is not a computable module ');
      for (const node of nodes)
        for (const output of Object.values(node.outputs))
          output.expr = output.expr.replace(new RegExp(`\\b${target}\\b`, 'g'), src);
    }
    await apply(d, restart, resume);
    setRewire(null);
    setNotice(` Connection applied : ${src} → ${targetKey}.  Calculation dependencies and graphs have been updated together . `);
  };
  const addNode = async () => {
    const a = newA,
      b = newB,
      stamp = Date.now().toString(36),
      id = 'custom_' + stamp,
      output = 'v_' + stamp;
    const templates: Record<string, { expr: string; title: string; unit: string }> = {
      decay: {
        expr: `${a} * (1 - exp(-${b}))`,
        title: ' First-order transformation ',
        unit: graph.variables[a]?.unit || 'g N',
      },
      min: { expr: `min(${a}, ${b})`, title: ' Minimum constraint ', unit: graph.variables[a]?.unit || 'g N' },
      sum: { expr: `${a} + ${b}`, title: ' Sum masses ', unit: graph.variables[a]?.unit || 'g N' },
      multiply: {
        expr: `${a} * ${b}`,
        title: ' Multiplication  /  Proportional Distribution ',
        unit: graph.variables[a]?.unit || '1',
      },
      monod: { expr: `${a} / max(${a} + ${b}, 1e-9)`, title: 'Monod Saturation function ', unit: '1' },
    };
    const t = templates[newTemplate],
      node: Process = {
        ...blank,
        id,
        model: model === 'all' ? 'dndc' : model,
        title: newTitle,
        function: t.title,
        description: ' Added from function library; participates in corresponding calculations after connecting to downstream functions, output pins, or next-day state . ',
        outputs: {
          [output]: {
            expr: t.expr,
            label: newTitle,
            unit: t.unit,
            kind: graph.variables[a]?.kind || 'nitrogen',
          },
        },
      };
    const d = clone(def);
    d.nodes.push(node);
    d.model_outputs[node.model].push(output);
    await apply(d);
    setSelected(id);
    setModel(node.model);
    setEditor(node);
    setDetailsOpen(true);
    setTab('process');
    setNotice(
      ' Function added and connected to observation output pins. Drag the new output pin to an input pin of a downstream module, or reference it in the function editor, to modify the corresponding process. . ',
    );
  };
  const loadFile = async (file: File) => {
    await control('pause');
    if (file.size > 5_000_000) throw Error(' File size must be less than 5 MB');
    const bytes = new Uint8Array(await file.arrayBuffer());
    let binary = '';
    for (let i = 0; i < bytes.length; i += 8192)
      binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
    const p = await api<ImportPreview>('data/preview', {
      filename: file.name,
      content: btoa(binary),
    });
    setImporter(p);
    setMapping(p.suggested);
    setModal('data');
  };
  const outputOptions = Object.entries(graph.variables).filter(([key]) => graph.producers[key]);
  const mathMetadata={...Object.fromEntries(Object.entries(spatialUnits).map(([key,unit])=>[key,{label:key,unit}])),...graph.variables};
  return (
    <MathProvider token={boot.token} metadata={mathMetadata} language="en"><div className="app-shell">
      <header className="app-header">
        <div>
          <div className="eyebrow">
             System board-level circuit  →  Model chip  →  Internal function circuit  · Python + TypeScript
          </div>
          <h1>Subsurface Nitrogen Lab</h1>
          <p>{def.scope}</p>
        </div>
        <div className="header-actions"><FormulaCatalogue definition={def} language="en"/>
          <button onClick={() => void act(async()=>{await control('pause');setModal('driverEntry');})}> Import driver data </button>
          <button onClick={() => void act(async()=>{await control('pause');setModal('caseImport');})}> Import complete case </button>
          <button
            onClick={() => {
              void control('pause');
              setModal('input');
            }}
          >
             Add driver port 
          </button>
          <button
            onClick={() =>
              void act(async () => {
                const r = await api<{ path: string }>('case/save', {});
                setNotice(' Model, data, and layout saved : ' + r.path);
              })
            }
          >
             Save version 
          </button>
          <a href="/api/case/export" download="nitrogen-case.json">
             Export case 
          </a>
          <a href="/api/netlist" download="nitrogen-netlist.json">
             Export connection netlist 
          </a>
          <a href="https://github.com/zhengxiangqun/subsurface-nitrogen-lab#numerical-method-and-scope" target="_blank" rel="noreferrer">
             Methods and solver scope
          </a>
        </div>
      </header>
      <input
        ref={fileRef}
        type="file"
        accept=".csv,.txt,.xlsx"
        hidden
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) void act(() => loadFile(f));
          e.target.value = '';
        }}
      />
      <div className="run-toolbar">
        <button
          className="primary"
          disabled={busy || snap.completed === snap.total}
          onClick={() => void act(() => control(snap.running ? 'pause' : 'run'))}
        >
          {snap.running ? ' Pause execution ' : ' Continuous run '}
        </button>
        <button disabled={busy} onClick={() => void act(() => control('step_node'))}>
           Single-step module 
        </button>
        <button disabled={busy} onClick={() => void act(() => control('step_day'))}>
           Run for one day 
        </button>
        <button onClick={() => void act(() => control('reset'))}> Reset </button>
        <button onClick={()=>setModal('resultsExport')}>Export simulation results</button>
        <div className="progress-label">
          <strong>
            {snap.completed} / {snap.total}  day 
          </strong>
          <span>
            {snap.running ? ' Computing ' : snap.error ? ' Calculation stopped ' : ' Paused '} ·  No. {snap.current_day} day 
            ·  Module  {snap.node_index + 1}/{snap.steps_per_day}{snap.subdaily&&!snap.subdaily.complete?` · Substep ${snap.subdaily.completed_substeps+1}/${snap.subdaily.total_substeps}`:""}
          </span>
        </div>
        <div className="run-progress">
          <i
            style={{
              width: `${((snap.completed + snap.node_index / snap.steps_per_day) / snap.total) * 100}%`,
            }}
          />
        </div>
        <label>
           Module spacing 
          <select
            aria-label=" Module execution interval "
            value={snap.delay}
            onChange={(e) => void act(() => control('speed', +e.target.value))}
          >
            <option value="0.6"> Slow  · 0.6 Seconds </option>
            <option value="0.15"> Conventional  · 0.15 Seconds </option>
            <option value="0.03"> Fast  · 0.03 Seconds </option>
            <option value="0.005"> Fastest  · 0.005 Seconds </option>
          </select>
        </label>
        <button
          disabled={!snap.completed}
          onClick={() => void act(() => control('seek', Math.max(0, snap.completed - 1)))}
        >
           Revert one day 
        </button>
      </div>
      {(error || snap.error) && (
        <div className="error-banner" role="alert">
          {error || ` No. ${snap.error?.day} day  · ${snap.error?.node}: ${snap.error?.message}`}
          <button onClick={() => setError('')}> Collapse hints. </button>
        </div>
      )}
      {notice && (
        <div className="notice-banner" role="status">
          {notice}
          <button onClick={() => setNotice('')}> Close </button>
        </div>
      )}
      <div className="status-strip">
        <span> Data. : {snap.dataset_name}</span>
        <span> Model revision  {snap.revision}</span>
        <button className="connection-badge" onClick={() => setModal('connections')}>
           Parameter Wiring  {graph.connection_check.parameters_connected}/
          {graph.connection_check.parameters_total} ·{' '}
          {graph.connection_check.ready ? ' Activated ' : ' Unconnected pin '}
        </button>
        <span> Most recently executed : {def.nodes.find((n) => n.id === snap.last_node)?.title || ' Not started '}</span>
        <span> Independent daily nitrogen residual : {number(snap.last_balance)} g N</span>
      </div>
      <nav className="workspace-views" aria-label=" Synchronized view ">
        <button aria-pressed={view === 'spatial'} onClick={() => switchView('spatial')}>2-D soil nitrogen transport</button>
        <button aria-pressed={view==='septic'} onClick={()=>switchView('septic')}>Septic tank and greywater routing</button>
        <button aria-pressed={view==='management'} onClick={()=>switchView('management')}>Irrigation and nitrogen inputs</button>
        <button aria-pressed={view === 'plants'} onClick={()=>switchView('plants')}>Plants and cultivation calendar</button>
        <button aria-pressed={view === 'design'} onClick={() => switchView('design')}>
           Circuit design and simulation 
        </button>
        <button aria-pressed={view === 'scene'} onClick={() => switchView('scene')}>
           Wastewater treatment and irrigation scene
        </button>
        <span> Same session  ·  Same revision  ·  Same clock and pause state </span>
      </nav>
      <main className={`main-layout ${detailsOpen && view !== 'spatial' && view !== 'plants' && view !== 'management' && view !== 'septic' ? 'with-inspector' : ''}`}>
        <section className="diagram-panel">
          {view === 'design' ? (
            <>
              <div className="model-tabs" role="tablist" aria-label=" View model ">
                <button role="tab" aria-selected={model === 'all'} onClick={() => setModel('all')}>
                   System board-level circuit 
                </button>
                {def.models.map((m) => (
                  <button
                    key={m.id}
                    role="tab"
                    aria-selected={model === m.id}
                    onClick={() => changeModel(m.id)}
                  >
                    {m.title}
                  </button>
                ))}
              </div>
              <div className="diagram-tools">
                <span> Drag title bar to move module  ·  Drag blank area to pan canvas  ·  Drag pin to modify connection  ·  Double-Click Module to Modify Function </span>
                <select
                  aria-label=" Internal module positioning "
                  value={selected || ''}
                  onChange={(e) => {
                    const n = def.nodes.find((n) => n.id === e.target.value);
                    if (n) {
                      setSelected(n.id);
                      setModel(n.model);
                      setChain(true);
                      setTab('process');
                      setDetailsOpen(true);
                    }
                  }}
                >
                  <option value=""> Internal module positioning …</option>
                  {def.nodes.map((n) => (
                    <option key={n.id} value={n.id}>
                      {n.title}
                    </option>
                  ))}
                </select>
                <label>
                  <input
                    type="checkbox"
                    checked={chain}
                    disabled={model === 'all'}
                    onChange={(e) => setChain(e.target.checked)}
                  />
                   View only the selected module and its adjacent connections 
                </label>
                <button
                  onClick={() => {
                    void control('pause');
                    setModal('add');
                  }}
                >
                  ＋  Add Function Module 
                </button>
                <button
                  onClick={() => {
                    void control('pause');
                    setDefinitionText(JSON.stringify(def, null, 2));
                    setModal('definition');
                  }}
                >
                   Edit full structure 
                </button>
                <button onClick={() => setDetailsOpen(true)}> Show instructions panel </button>
              </div>
              <div className="graph-canvas">
                <ModelGraph
                  definition={def}
                  graph={graph}
                  snapshot={snap}
                  model={model}
                  selected={selected}
                  chain={chain}
                  onSelect={(id) => {
                    setSelected(id);
                    const target = def.nodes.find((node) => node.id === id);
                    if (target && target.model !== model) {
                      setModel(target.model);
                      setChain(false);
                    }
                    setEditor(null);
                    setTab('process');
                    setDetailsOpen(true);
                  }}
                  onEdit={openEdit}
                  onModel={changeModel}
                  onConnect={onConnection}
                  onLayout={(p) => {
                    setBoot((current) =>
                      current
                        ? {
                            ...current,
                            definition: {
                              ...current.definition,
                              layout: { ...current.definition.layout, ...p },
                            },
                          }
                        : current,
                    );
                    layoutSaveRef.current = layoutSaveRef.current
                      .catch(() => undefined)
                      .then(() => api('layout', { positions: p }))
                      .catch((e) => setError(' Layout save failed : ' + String(e)));
                  }}
                />
              </div>
              <div className="graph-legend">
                {Object.entries({
                  water: ' Water ',
                  nitrogen: ' Nitrogen ',
                  carbon: ' Carbon ',
                  crop: ' Crop ',
                  gas: ' Gaseous Products ',
                  parameter: ' Editable parameters ',
                  state: ' Previous day’s state ',
                }).map(([key, label]) => (
                  <span key={key}>
                    <i style={{ background: colors[key] }} />
                    {label}
                  </span>
                ))}
                <span> Solid lines indicate current computational dependencies; dashed ’next-day’ links represent state feedback. Arrows indicate execution direction . </span>
              </div>
            </>
          ) : view === 'septic' ? <SepticView token={boot.token} snapshot={snap} language="en" onApplied={accept} onInspect={id=>{setSelected(id);setModel('adm1');setTab('process');setDetailsOpen(true);switchView('design');}}/> : view === 'management' ? <ManagementView token={boot.token} snapshot={snap} language="en" onApplied={accept} onInspect={id=>{setSelected(id);setModel('hydrus');setTab('process');setDetailsOpen(true);switchView('design');}}/> : view === 'plants' ? <PlantCalendar token={boot.token} snapshot={snap} language="en" onApplied={accept} onInspect={id=>{if(!def.nodes.some(n=>n.id===id))return;setSelected(id);setModel('dssat');setTab('process');setDetailsOpen(true);switchView('design');}}/> : view === 'spatial' ? <SpatialView snapshot={snap} token={boot.token}/> : (
            <Scene
              definition={def}
              graph={graph}
              snapshot={snap}
              onModel={changeModel}
              onProcess={(id) => {
                setSelected(id);
                setModel(def.nodes.find((n) => n.id === id)!.model);
                setTab('process');
                setDetailsOpen(true);
              }}
              onScenario={(load) =>
                void act(async () => {
                  setSnap(await api<Snapshot>('scenario', { load }));
                  setNotice(' Irrigation scenario switched; restarting calculation from beginning; raw water nitrogen input unchanged . ');
                })
              }
              onDesign={() => switchView('design')}
              onPlants={() => switchView('plants')}
            />
          )}
        </section>
        <aside className={`inspector ${detailsOpen && view !== 'spatial' && view !== 'plants' && view !== 'management' && view !== 'septic' ? 'is-open' : ''}`}>
          <button className="drawer-close" onClick={() => setDetailsOpen(false)}>
             Close help  /  Edit panel 
          </button>
          <div className="inspect-tabs">
            <button aria-pressed={tab === 'process'} onClick={() => setTab('process')}>
               Module function 
            </button>
            <button
              aria-pressed={tab === 'theory'}
              onClick={() => {
                setTab('theory');
                setTheoryDraft(null);
              }}
            >
               Principle Description 
            </button>
            <button
              aria-pressed={tab === 'parameters'}
              onClick={() => {
                setTab('parameters');
                setParameterDraft(clone(def));
                void control('pause');
              }}
            >
               Parameters  /  Initial value 
            </button>
            <button aria-pressed={tab === 'log'} onClick={() => setTab('log')}>
               Log 
            </button>
          </div>
          {tab === 'process' &&
            (selectedNode ? (
              <>
                <div className="inspect-heading">
                  <span>
                    {def.models.find((m) => m.id === selectedNode.model)?.title} · {selectedNode.id}
                  </span>
                  <h2>{selectedNode.title}</h2>
                  <p>{selectedNode.description}</p>
                </div>
                <div className="inspect-content">
                  {selectedNode.time_domain==='septic_substep'&&<SubdailyMonitor definition={def} snapshot={snap} language="en" node={selectedNode.id}/>}
                  <div className="function-caption">ƒ {selectedNode.function}</div>
                  <div className="row-buttons">
                    <button onClick={() => openEdit(selectedNode.id)}> Edit this module </button>
                    <button onClick={() => void act(() => openIsolation('node', selectedNode.id))}>
                       Isolate this function 
                    </button>
                    <button
                      aria-pressed={Boolean(pendingBreak)}
                      onClick={() =>
                        void act(() =>
                          control(
                            'breakpoints',
                            pendingBreak
                              ? snap.breakpoints.filter((id) => id !== selectedNode.id)
                              : [...snap.breakpoints, selectedNode.id],
                          ),
                        )
                      }
                    >
                      {pendingBreak ? ' Remove breakpoint ' : ' Set as breakpoint '}
                    </button>
                    <button onClick={() => void act(removeNode)}> Delete module </button>
                  </div>
                  <div className="source-stamp">
                    {trace
                      ? ` Current value from day  ${trace.day}  day  ·  Revision  ${trace.revision} ·  Execution sequence number  ${trace.sequence}`
                      : ' Not executed; input/output values will appear during stepwise calculation '}
                  </div>
                  <details className="principle-block" open>
                    <summary> Principle of this module </summary>
                    <p>{selectedNode.principle}</p>
                  </details>
                  {editor?.id === selectedNode.id && (
                    <div className="function-editor">
                      <label>
                         Module name 
                        <input
                          value={editor.title}
                          onChange={(e) => setEditor({ ...editor, title: e.target.value })}
                        />
                      </label>
                      <label>
                         Function type  /  Name 
                        <input
                          value={editor.function}
                          onChange={(e) => setEditor({ ...editor, function: e.target.value })}
                        />
                      </label>
                      <label>
                         Function and role 
                        <textarea
                          rows={3}
                          value={editor.description}
                          onChange={(e) => setEditor({ ...editor, description: e.target.value })}
                        />
                      </label>
                      <label>
                         Explanation of this module’s principle 
                        <textarea
                          rows={5}
                          value={editor.principle}
                          onChange={(e) => setEditor({ ...editor, principle: e.target.value })}
                        />
                      </label>
                      <label>Calculation time domain<select aria-label="Function time domain" value={editor.time_domain||'daily'} onChange={e=>setEditor({...editor,time_domain:e.target.value==='daily'?undefined:e.target.value})}><option value="daily">Daily</option><option value="septic_substep">Tank substep (integrate rates and flows with dt)</option></select></label>
                      {editor.time_domain==='septic_substep'&&<div>{Object.entries(editor.outputs).map(([key,out])=><label key={key}>{key} daily aggregation<select aria-label={`Aggregation ${key}`} value={out.aggregation||'last'} onChange={e=>setEditor({...editor,outputs:{...editor.outputs,[key]:{...out,aggregation:e.target.value as 'sum'|'last'}}})}><option value="last">Last substep-end value</option><option value="sum">Sum step-integrated transfers</option></select></label>)}</div>}
                      {Object.entries(editor.outputs).map(([key, out]) => (
                        <div className="formula-edit" key={key}><MathFormula source={out.expr} lhs={key}/>
                          <label>
                            {out.label} · <code>{key}</code>
                            <textarea
                              aria-label={`${key} calculation formula `}
                              rows={3}
                              value={out.expr}
                              onChange={(e) =>
                                setEditor({
                                  ...editor,
                                  outputs: {
                                    ...editor.outputs,
                                    [key]: { ...out, expr: e.target.value },
                                  },
                                })
                              }
                            />
                          </label>
                          <div className="formula-meta">
                            <input
                              aria-label={`${key} name `}
                              value={out.label}
                              onChange={(e) =>
                                setEditor({
                                  ...editor,
                                  outputs: {
                                    ...editor.outputs,
                                    [key]: { ...out, label: e.target.value },
                                  },
                                })
                              }
                            />
                            <input
                              aria-label={`${key} unit `}
                              value={out.unit}
                              onChange={(e) =>
                                setEditor({
                                  ...editor,
                                  outputs: {
                                    ...editor.outputs,
                                    [key]: { ...out, unit: e.target.value },
                                  },
                                })
                              }
                            />
                          </div>
                        </div>
                      ))}
                      <label>
                         Computation start point after application. 
                        <select value={restart} onChange={(e) => setRestart(e.target.value)}>
                          <option value="all"> Full recalculation (for model optimization comparison) ) </option>
                          <option value="current"> Recalculate from current day (retain completed days) ) </option>
                        </select>
                      </label>
                      <button
                        className="primary"
                        disabled={busy}
                        onClick={() => void act(() => saveNode(false))}
                      >
                         Validate formula and apply 
                      </button>
                      <button
                        className="primary"
                        disabled={busy}
                        onClick={() => void act(() => saveNode(true))}
                      >
                         Apply function and continue simulation. 
                      </button>
                      <button onClick={() => setEditor(null)}> Cancel Editing </button>
                      <p className="muted">
                         Variables can be copied from the table below; supported min, max, exp, log, sqrt, sin, cos, floor, clamp and Python Conditional expression. Exponents use
                        **. 
                      </p>
                    </div>
                  )}
                  <h3> Role of input parameters in this module </h3>
                  <table className="values-table">
                    <thead>
                      <tr>
                        <th> Input  /  Parameters </th>
                        <th> Current value </th>
                      </tr>
                    </thead>
                    <tbody>
                      {graph.dependencies[selectedNode.id].map((key) => (
                        <tr key={key}>
                          <td>
                            <strong>{graph.variables[key].label}</strong>
                            <code>{key}</code>
                            <small>
                               From : 
                              {graph.producers[key]
                                ? def.nodes.find((n) => n.id === graph.producers[key])?.title
                                : graph.variables[key].kind === 'state'
                                  ? ' Previous day’s state '
                                  : graph.variables[key].kind === 'parameter'
                                    ? ' Model parameters '
                                    : ' Import driver  /  Constant '}
                            </small>
                          </td>
                          <td>
                            {number(trace?.inputs[key] ?? sourceValue(key))}
                            <small>{graph.variables[key].unit}</small>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <h3> Final source of function and output </h3>
                  {Object.entries(selectedNode.outputs).map(([key, out]) => (
                    <div className="formula-result" key={key}>
                      <div>
                        <b>{out.label}</b>
                        <span>
                          {number(trace?.outputs[key])} {out.unit}
                        </span>
                      </div>
                      <MathFormula source={out.expr} lhs={key}/>
                      <small>
                         Within this module : 
                        {Object.keys(selectedNode.outputs)
                          .filter((v) => graph.output_dependencies[v]?.includes(key))
                          .map((v) => selectedNode.outputs[v].label)
                          .join(', ') || ' No subsequent internal calculations '}
                        ;  Downstream : 
                        {graph.edges
                          .filter((e) => e.source === selectedNode.id && e.variable === key)
                          .map((e) => def.nodes.find((n) => n.id === e.target)?.title)
                          .join(', ') || ' Observed output '}
                        {Object.entries(def.commits)
                          .filter(([, v]) => v === key)
                          .map(([k]) => ';  Next day  ' + def.states[k].label)}
                      </small>
                      <button onClick={() => setPlotVar(key)}> View this result curve </button>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <div className="empty-state">
                <h2> Select internal computational module </h2>
                <p>
                   Click ”Expand” from Overview, then click internal modules to view parameter contributions, full functions, real-time calculation results, and downstream effects . 
                </p>
                <button
                  onClick={() => {
                    setModel('adm1');
                    setSelected('source');
                  }}
                >
                   View influent diversion module 
                </button>
              </div>
            ))}
          {tab === 'theory' && (
            <div className="inspect-content">
              <label>
                 Model principle 
                <select
                  aria-label=" Principle Description Model "
                  value={theoryModel.id}
                  onChange={(e) => {
                    setModel(e.target.value);
                    setTheoryDraft(null);
                  }}
                >
                  {def.models.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.title} · {m.reference}
                    </option>
                  ))}
                </select>
              </label>
              <h2>{theoryModel.title} ·  Principle </h2>
              <button onClick={() => void act(() => openIsolation('model', theoryModel.id))}>
                 Run this model independently 
              </button>
              <p className="theory-text">{theoryModel.principle}</p>
              <div className="theory-equations">
                {theoryModel.equations.map((eq) => (
                  <MathFormula key={eq} source={eq} mode="summary"/>
                ))}
              </div>
              <h3> Boundary and approximation calculation </h3>
              <ul className="assumptions">
                {theoryModel.assumptions.map((a) => (
                  <li key={a}>{a}</li>
                ))}
              </ul>
              {theoryModel.source_url && (
                <a href={theoryModel.source_url} target="_blank" rel="noreferrer">
                   Original Model Documentation 
                </a>
              )}
              <button
                onClick={() => {
                  setTheoryDraft(clone(theoryModel));
                  void control('pause');
                }}
              >
                 Edit model principle description 
              </button>
              {theoryDraft?.id === theoryModel.id && (
                <div className="function-editor">
                  <label>
                     Model principle 
                    <textarea
                      rows={7}
                      value={theoryDraft.principle}
                      onChange={(e) =>
                        setTheoryDraft({ ...theoryDraft, principle: e.target.value })
                      }
                    />
                  </label>
                  <label>
                     Primary equations (one per line) ) 
                    <textarea
                      rows={5}
                      value={theoryDraft.equations.join('\n')}
                      onChange={(e) =>
                        setTheoryDraft({ ...theoryDraft, equations: e.target.value.split('\n') })
                      }
                    />
                  </label>
                  <label>
                     Assumptions and boundaries (one per line) ) 
                    <textarea
                      rows={6}
                      value={theoryDraft.assumptions.join('\n')}
                      onChange={(e) =>
                        setTheoryDraft({ ...theoryDraft, assumptions: e.target.value.split('\n') })
                      }
                    />
                  </label>
                  <button
                    className="primary"
                    onClick={() =>
                      void act(async () => {
                        const d = clone(def);
                        d.models = d.models.map((m) => (m.id === theoryDraft.id ? theoryDraft : m));
                        await apply(d, 'current');
                        setTheoryDraft(null);
                      })
                    }
                  >
                     Save description and retain completed days 
                  </button>
                </div>
              )}
              <h3> Principles of all internal modules </h3>
              {def.nodes
                .filter((n) => n.model === theoryModel.id)
                .map((n) => (
                  <details className="principle-block" key={n.id}>
                    <summary>
                      {n.title} · {n.function}
                    </summary>
                    <p>{n.principle}</p>
                    <p className="muted"> Function : {n.description}</p>
                    {Object.entries(n.outputs).map(([key, o]) => (
                      <MathFormula key={key} source={o.expr} lhs={key}/>
                    ))}
                    <button onClick={() => openEdit(n.id)}> Edit this module and its principles </button>
                  </details>
                ))}
            </div>
          )}
          {tab === 'parameters' && parameterDraft && (
            <div className="inspect-content">
              <h2> Editable parameters </h2>
              <button onClick={() => setModal('parameter')}>＋  Add parameter port </button>
              <p className="muted"> Modifications validated for parameter ranges and physical constraints; current model retains original values until saved . </p>
              <label>
                 Parameter Range 
                <select
                  aria-label=" Parameter Model Scope "
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                >
                  <option value="all"> All models </option>
                  {def.models.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.title}
                    </option>
                  ))}
                </select>
              </label>
              {Object.entries(parameterDraft.parameters)
                .filter(([, p]) => model === 'all' || p.model === model)
                .map(([key, p]) => (
                  <label className="parameter-row" key={key}>
                    <span>
                      {p.label}
                      <code>
                        {key} · {p.unit}
                      </code>
                    </span>
                    <input
                      type="number"
                      aria-label={p.label}
                      step="any"
                      min={p.min}
                      max={p.max}
                      value={p.value}
                      onChange={(e) =>
                        setParameterDraft({
                          ...parameterDraft,
                          parameters: {
                            ...parameterDraft.parameters,
                            [key]: { ...p, value: +e.target.value },
                          },
                        })
                      }
                    />
                  </label>
                ))}
              <details>
                <summary> Initial state </summary>
                {Object.entries(parameterDraft.states)
                  .filter(([, p]) => model === 'all' || p.model === model)
                  .map(([key, p]) => (
                    <label className="parameter-row" key={key}>
                      <span>
                        {p.label}
                        <code>{p.unit}</code>
                      </span>
                      <input
                        aria-label={`${p.label} Initial value `}
                        type="number"
                        min="0"
                        step="any"
                        value={p.value}
                        onChange={(e) =>
                          setParameterDraft({
                            ...parameterDraft,
                            states: {
                              ...parameterDraft.states,
                              [key]: { ...p, value: +e.target.value },
                            },
                          })
                        }
                      />
                    </label>
                  ))}
              </details>
              <label>
                 Computation start point after application. 
                <select value={restart} onChange={(e) => setRestart(e.target.value)}>
                  <option value="current"> Retain state and recalculate from current day </option>
                  <option value="all"> Recalculate from day one (select when modifying initial state) ) </option>
                </select>
              </label>
              <button
                className="primary"
                disabled={busy}
                onClick={() => void act(() => apply(parameterDraft, restart, true))}
              >
                 Apply parameters and continue simulation. 
              </button>
              <button
                disabled={busy}
                onClick={() => void act(() => apply(parameterDraft, restart, false))}
              >
                 Apply parameters only 
              </button>
            </div>
          )}
          {tab === 'log' && (
            <div className="inspect-content">
              <h2> Execution and modification log </h2>
              {snap.events
                .slice()
                .reverse()
                .map((e, i) => (
                  <div className="log-entry" key={i}>
                    <time>{new Date(e.time).toLocaleTimeString('zh-CN', { hour12: false })}</time>
                    <p>{e.message}</p>
                  </div>
                ))}
              <details>
                <summary> Calculation order (automatically sorted by actual dependencies) ) </summary>
                <ol>
                  {graph.order.map((key) => (
                    <li key={key}>{def.nodes.find((n) => n.id === key)?.title}</li>
                  ))}
                </ol>
              </details>
              {graph.warnings.map((w) => (
                <p className="warning" key={w}>
                  {w}
                </p>
              ))}
            </div>
          )}
        </aside>
      </main>
      <section className="live-section">
        <div className="section-title">
          <h2> Synchronized observations across all models </h2>
          <span>
             Each module tags its calculation date; unexecuted values retain the previous executed date; states are submitted after daily conservation checks pass . 
          </span>
          <a href="/api/results.csv" download="nitrogen-process-results.csv">
             Export all daily intermediate variables 
          </a>
        </div>
        <div className="model-observations">
          {def.models.map((m) => (
            <article key={m.id}>
              <h3>{m.title}</h3>
              {def.model_outputs[m.id].map((key) => (
                <div className="live-value" key={key}>
                  <span>
                    {graph.variables[key].label}
                    <small>
                       From  {def.nodes.find((n) => n.id === graph.producers[key])?.title} ·  No. {' '}
                      {dailyObservation(graph,snap,key).day ?? '—'}  day
                    </small>
                  </span>
                  <b>
                    {number(sourceValue(key))}
                    <small>{graph.variables[key].unit}</small>
                  </b>
                </div>
              ))}
            </article>
          ))}
        </div>
        <div className="curve-layout">
          <div>
            <label>
               Observation probe  /  Any internal result 
              <select
                aria-label=" Result curve variable "
                value={plotVar}
                onChange={(e) => setPlotVar(e.target.value)}
              >
                {outputOptions.map(([key, m]) => (
                  <option value={key} key={key}>
                    {m.label} · {key} [{m.unit}]
                  </option>
                ))}
              </select>
            </label>
            <Curve
              rows={plotRows}
              variable={plotVar}
              label={variableMeta?.label || plotVar}
              unit={variableMeta?.unit || ''}
              kind={variableMeta?.kind}
            />
          </div>
          <div className="all-traces">
            <h3> Instantaneous results for each internal module </h3>
            <div className="trace-scroll">
              <table>
                <thead>
                  <tr>
                    <th> Execution order </th>
                    <th> Module </th>
                    <th> Daily calculation </th>
                    <th> Output results </th>
                  </tr>
                </thead>
                <tbody>
                  {graph.order.map((id, i) => {
                    const n = def.nodes.find((n) => n.id === id)!,
                      t = snap.trace[id];
                    return (
                      <tr
                        className={snap.last_node === id ? 'last-row' : ''}
                        key={id}
                        onClick={() => {
                          setSelected(id);
                          setModel(n.model);
                        }}
                      >
                        <td>{i + 1}</td>
                        <td>{n.title}</td>
                        <td>{t?.day ?? '—'}</td>
                        <td>
                          {Object.entries(t?.outputs || {}).map(([key, value]) => (
                            <span key={key}>
                              {graph.variables[key]?.label}: {number(value)}{' '}
                              {graph.variables[key]?.unit}
                            </span>
                          ))}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </section>
      <footer>
         Python calculations run locally. Editable source: backend and frontend/src. External native solvers are not bundled.
      </footer>
      {modal === 'driverEntry' && <DriverEntry fields={boot.fields} totalDays={snap.total} language="en" onClose={()=>setModal(null)} onPreview={loadFile} onMode={setImportMode}/>}
      {modal === 'data' && importer && (
        <div className="modal-backdrop">
          <section
            className="modal wide"
            role="dialog"
            aria-modal="true"
            aria-label=" Import data column mapping "
          >
            <div className="section-title">
              <h2> Import data  · {importer.filename}</h2>
              <button onClick={() => setModal(null)}> Close </button>
            </div>
            <p>
              {importer.rows}  Row. Target units are as follows; convert to ”original value”  ×  Multiplier  +
               Offset. Unmapped optional parameters explicitly adopt default values from the table; blank numeric rows are not auto-filled. . 
            </p>
            {importer.sheet_name && <p>Worksheet: {importer.sheet_name}</p>}
            <table className="mapping-table">
              <thead>
                <tr>
                  <th> System input  /  target unit </th>
                  <th> File columns </th>
                  <th> Multiplier </th>
                  <th> Offset </th>
                </tr>
              </thead>
              <tbody>
                {boot.fields.map((f) => (
                  <tr key={f.key}>
                    <td>
                      {f.label} · {f.unit}
                      <small>
                        {f.default == null
                          ? ' Auto-sequential numbering enabled '
                          : `${f.key === 'q_l_d' || f.key === 'tn_mg_l' ? ' Must be mapped ' : ' When not mapped : ' + f.default}`}
                      </small>
                    </td>
                    <td>
                      <select
                        aria-label={`${f.label} Corresponding column `}
                        value={mapping[f.key]?.column || ''}
                        onChange={(e) =>
                          setMapping({
                            ...mapping,
                            [f.key]: { ...mapping[f.key], column: e.target.value },
                          })
                        }
                      >
                        <option value="">
                          {f.key === 'day' ? ' Auto-numbering ' : ' Use default  /  Not mapped '}
                        </option>
                        {importer.columns.map((c) => (
                          <option key={c}>{c}</option>
                        ))}
                      </select>
                    </td>
                    <td>
                      <input
                        type="number"
                        step="any"
                        aria-label={`${f.label} Multiplier `}
                        value={mapping[f.key]?.scale ?? 1}
                        onChange={(e) =>
                          setMapping({
                            ...mapping,
                            [f.key]: { ...mapping[f.key], scale: +e.target.value },
                          })
                        }
                      />
                    </td>
                    <td>
                      <input
                        type="number"
                        step="any"
                        aria-label={`${f.label} Offset `}
                        value={mapping[f.key]?.offset ?? 0}
                        onChange={(e) =>
                          setMapping({
                            ...mapping,
                            [f.key]: { ...mapping[f.key], offset: +e.target.value },
                          })
                        }
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <label>
               Import method 
              <select
                aria-label=" Data import method. "
                value={importMode}
                onChange={(e) => setImportMode(e.target.value)}
              >
                <option value="replace"> Replace driver data and recalculate from start </option>
                <option value="append"> Append after existing drivers (preserve completed status) ) </option>
              </select>
            </label>
            <button
              className="primary"
              disabled={busy}
              onClick={() =>
                void act(async () => {
                  const r = await api<{ snapshot: Snapshot; defaults: string[] }>('data/apply', {
                    upload_id: importer.upload_id,
                    mapping,
                    mode: importMode,
                  });
                  setSnap(r.snapshot);
                  setModal(null);
                  setNotice(' Data imported successfully. Default option. : ' + (r.defaults.join('; ') || ' None '));
                })
              }
            >
               Validate and import into calculation system 
            </button>
            <a href="/api/data/template.csv" download>
               Download 7 daily data template 
            </a>
            <details>
              <summary> Preview file 8 Row </summary>
              <pre>{JSON.stringify(importer.preview, null, 2)}</pre>
            </details>
          </section>
        </div>
      )}
      {modal === 'isolate' && isolate && (
        <div className="modal-backdrop">
          <section
            className="modal wide"
            role="dialog"
            aria-modal="true"
            aria-label=" Isolate model and function operations "
          >
            <div className="section-title">
              <h2> Isolation operation  · {isolate.title}</h2>
              <button onClick={() => setModal(null)}> Close </button>
            </div>
            <p>
               Invoke current revision {isolate.revision}
               the same set of functions. The external boundaries and parameters below can be modified independently. Main-simulation inventory and progress are preserved. This evaluates one daily model step or one function.
            </p>
            <div className="row-buttons">
              <button onClick={() => void act(() => openIsolation(isolate.kind, isolate.id))}>
                 Re-fetch values from main simulation 
              </button>
              <button
                onClick={() => {
                  setIsolateValues(Object.fromEntries(isolate.inputs.map((f) => [f.key, ''])));
                  setIsolateResult(null);
                }}
              >
                 Clear and Manually Enter 
              </button>
            </div>
            <div className="isolated-inputs">
              <table>
                <thead>
                  <tr>
                    <th> Required input  /  Parameters </th>
                    <th> Independent numerical value </th>
                    <th> Unit  /  Source </th>
                  </tr>
                </thead>
                <tbody>
                  {isolate.inputs.map((f) => (
                    <tr key={f.key}>
                      <td>
                        {f.meta.label}
                        <code style={{ display: 'block', fontSize: 11 }}>{f.key}</code>
                      </td>
                      <td>
                        <input
                          aria-label={` Isolation input  ${f.key}`}
                          type="number"
                          step="any"
                          value={isolateValues[f.key]}
                          placeholder=" Please enter "
                          onChange={(e) => {
                            setIsolateValues({
                              ...isolateValues,
                              [f.key]: e.target.value === '' ? '' : +e.target.value,
                            });
                            setIsolateResult(null);
                          }}
                        />
                      </td>
                      <td>
                        {f.meta.unit}
                        <small style={{ display: 'block' }}>
                           From 
                          {graph.producers[f.key]
                            ? def.nodes.find((n) => n.id === graph.producers[f.key])?.title
                            : f.meta.kind === 'parameter'
                              ? ' Model parameters '
                              : f.meta.kind === 'state'
                                ? ' Initial / Existing State '
                                : ' Driver data or constant '}
                        </small>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <button
              className="primary"
              disabled={busy || Object.values(isolateValues).some((v) => v === '')}
              onClick={() =>
                void act(async () =>
                  setIsolateResult(
                    await api<IsolationResult>('isolate/run', {
                      kind: isolate.kind,
                      id: isolate.id,
                      revision: isolate.revision,
                      values: isolateValues,
                    }),
                  ),
                )
              }
            >
               Run isolated calculation 
            </button>
            {isolateResult && (
              <>
                <h3> Actual computation result  · {Object.keys(isolateResult.trace).length} Function modules executed </h3>
                <div className="isolated-results">
                  <table>
                    <thead>
                      <tr>
                        <th> Output </th>
                        <th> Results </th>
                        <th> Unit  /  Calculation source </th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(isolateResult.outputs).map(([key, value]) => (
                        <tr key={key}>
                          <td>
                            {graph.variables[key]?.label}
                            <code style={{ display: 'block', fontSize: 11 }}>{key}</code>
                          </td>
                          <td>{number(value)}</td>
                          <td>
                            {graph.variables[key]?.unit}
                            <small style={{ display: 'block' }}>
                              {def.nodes.find((n) => n.id === graph.producers[key])?.title}
                            </small>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {Object.entries(isolateResult.balances).map(([key, value]) => (
                  <p className="source-stamp" key={key}>
                    {key} = {number(value)}
                  </p>
                ))}
                <details>
                  <summary> Independent input-output records for each internal function </summary>
                  <pre>{JSON.stringify(isolateResult.trace, null, 2)}</pre>
                </details>
              </>
            )}
          </section>
        </div>
      )}
      {modal === 'connections' && (
        <div className="modal-backdrop">
          <section className="modal wide" role="dialog" aria-label=" Parameter-Function Connection Check ">
            <div className="section-title">
              <h2> Parameters  →  Function module  →  Final result </h2>
              <button onClick={() => setModal(null)}> Close </button>
            </div>
            <p>
              {graph.connection_check.parameters_connected}/
              {graph.connection_check.parameters_total}{' '}
               Parameters integrated into the final computation chain. Each corresponds to an actual expression dependency; unconnected parameters and driver pins are checked before execution . 
            </p>
            {!graph.connection_check.ready && (
              <p className="warning">
                 Not connected : 
                {[
                  ...graph.connection_check.unconnected_parameters,
                  ...graph.connection_check.unconnected_inputs,
                ].join(', ')}
              </p>
            )}
            <table>
              <thead>
                <tr>
                  <th> Parameters </th>
                  <th> Directly entered module  /  Function </th>
                  <th> Final outcome affected and next-day state </th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(graph.parameter_connections).map(([key, c]) => (
                  <tr key={key}>
                    <td>
                      {def.parameters[key].label}
                      <code style={{ display: 'block' }}>
                        {key} = {number(def.parameters[key].value)} {def.parameters[key].unit}
                      </code>
                    </td>
                    <td>
                      {c.direct_nodes.map((id) => (
                        <button
                          style={{ display: 'block', marginBottom: 5, fontSize: 11 }}
                          key={id}
                          onClick={() => {
                            setModal(null);
                            setModel(def.nodes.find((n) => n.id === id)!.model);
                            setSelected(id);
                            setTab('process');
                            setDetailsOpen(true);
                          }}
                        >
                          {def.nodes.find((n) => n.id === id)?.title}
                        </button>
                      ))}
                    </td>
                    <td>
                      {c.final_outputs.map((v) => (
                        <span style={{ display: 'inline-block', margin: '2px 7px 2px 0' }} key={v}>
                          {graph.variables[v].label}
                        </span>
                      ))}
                      <small style={{ display: 'block' }}>
                         State feedback : {c.next_states.map((k) => def.states[k].label).join(', ') || ' None '}
                      </small>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <h3> Sources of all output pins </h3>
            <table>
              <tbody>
                {Object.entries(graph.connection_check.output_origins).map(([key, source]) => (
                  <tr key={key}>
                    <td>
                      {graph.variables[key].label} · {key}
                    </td>
                    <td>← {def.nodes.find((n) => n.id === source)?.title}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
      )}
      {modal === 'parameter' && (
        <div className="modal-backdrop">
          <section className="modal" role="dialog" aria-label=" Add parameter port ">
            <div className="section-title">
              <h2> Add parameter input port </h2>
              <button onClick={() => setModal(null)}> Close </button>
            </div>
            <p>
               Parameters Serve as Actual Function Inputs. Once Added, They Appear in the Parameter Pin Group of Their Associated Model and Require Connection to a Function to Enable Full-System Execution . 
            </p>
            {(['key', 'label', 'unit'] as const).map((key) => (
              <label key={key}>
                {{ key: ' Variable name  (p_ Start ) ', label: ' Name ', unit: ' Unit ' }[key]}
                <input
                  value={newParameter[key]}
                  onChange={(e) => setNewParameter({ ...newParameter, [key]: e.target.value })}
                />
              </label>
            ))}
            {(['value', 'min', 'max'] as const).map((key) => (
              <label key={key}>
                {{ value: ' Parameter Value ', min: ' Lower limit ', max: ' Upper limit ' }[key]}
                <input
                  type="number"
                  step="any"
                  value={newParameter[key]}
                  onChange={(e) => setNewParameter({ ...newParameter, [key]: +e.target.value })}
                />
              </label>
            ))}
            <button
              className="primary"
              onClick={() =>
                void act(async () => {
                  if (!newParameter.key.startsWith('p_')) throw Error(' Parameter Variable Names Must Begin With p_ Start ');
                  if (def.parameters[newParameter.key]) throw Error(' Parameter Already Exists; Please Edit the Existing Parameter ');
                  const owner = model === 'all' ? selectedNode?.model || 'dndc' : model,
                    d = clone(def);
                  const { key, ...meta } = newParameter;
                  d.parameters[key] = { ...meta, model: owner };
                  await apply(d, 'current');
                  setModel(owner);
                  setChain(false);
                  setNotice(
                    ' Parameter Pin Added but Not Yet Connected to Function. Drag This Pin to a Function Input or Reference It in the Function Expression . ',
                  );
                })
              }
            >
               Add Actual Parameter Pin 
            </button>
          </section>
        </div>
      )}
      {modal === 'input' && <DriverPorts definition={def} graph={graph} fields={boot.fields} language="en" onClose={()=>setModal(null)} onApply={async d=>{await apply(d,'current');}} onInspect={id=>{setModal(null);setView('design');setModel('all');openEdit(id);}}/>}
      {modal === 'resultsExport' && <ResultsExport language="en" onClose={()=>setModal(null)} onPrepare={()=>api<ExportCapture>('results/prepare',{})} onSpatial={()=>{setModal(null);setView('spatial');}}/>}
      {modal === 'caseImport' && <CaseImport language="en" onClose={()=>setModal(null)} onPreview={(value,resume)=>api<CasePreview>('case/preview',{case:value,resume})} onApply={async(value,resume)=>{await api('case/save',{});const b=await api<Bootstrap>('case/import',{case:value,resume});accept(b);setModal(null);setNotice('Complete case applied; paused.');}}/>}
      {modal === 'add' && (
        <div className="modal-backdrop">
          <section className="modal" role="dialog" aria-modal="true" aria-label=" Add Function Module ">
            <div className="section-title">
              <h2> Graphical function library </h2>
              <button onClick={() => setModal(null)}> Close </button>
            </div>
            <label>
               Function type 
              <select value={newTemplate} onChange={(e) => setNewTemplate(e.target.value)}>
                <option value="decay"> First-order transformation : A × (1−exp(−B))</option>
                <option value="min"> Minimum constraint : min(A,B)</option>
                <option value="sum"> Sum masses : A+B</option>
                <option value="multiply"> Multiplication  /  Proportional Distribution : A×B</option>
                <option value="monod">Monod Saturated : A/(A+B)</option>
              </select>
            </label>
            <label>
               Module name 
              <input value={newTitle} onChange={(e) => setNewTitle(e.target.value)} />
            </label>
            {[
              ['A', newA, setNewA],
              ['B', newB, setNewB],
            ].map(([label, value, setter]) => (
              <label key={String(label)}>
                 Input {String(label)}
                <select
                  value={String(value)}
                  onChange={(e) => (setter as (v: string) => void)(e.target.value)}
                >
                  {Object.entries(graph.variables).map(([key, m]) => (
                    <option key={key} value={key}>
                      {m.label} · {key} [{m.unit}]
                    </option>
                  ))}
                </select>
              </label>
            ))}
            <p className="muted">
               Module will be placed in {def.models.find((m) => m.id === (model === 'all' ? 'dndc' : model))?.title}
              .  After adding, double-click to edit formula; drag output port to downstream calculations . 
            </p>
            <button className="primary" disabled={busy} onClick={() => void act(addNode)}>
               Add and Open Function Editor 
            </button>
          </section>
        </div>
      )}
      {modal === 'definition' && (
        <div className="modal-backdrop">
          <section className="modal wide" role="dialog" aria-label=" Complete model structure editing ">
            <div className="section-title">
              <h2> Complete model structure </h2>
              <button onClick={() => setModal(null)}> Close </button>
            </div>
            <p>
               Includes functions, parameters, initial values, output pins, and next-day state mapping. Before application, check for unconnected variables, circular dependencies, unit consistency, and required budget outputs. . 
            </p>
            <textarea
              className="definition-editor"
              value={definitionText}
              onChange={(e) => setDefinitionText(e.target.value)}
            />
            <button
              className="primary"
              disabled={busy}
              onClick={() => void act(() => apply(JSON.parse(definitionText), 'all'))}
            >
               Validate structure and apply 
            </button>
          </section>
        </div>
      )}
      {rewire && (
        <div className="modal-backdrop">
          <section className="modal" role="dialog" aria-label=" Apply graphical connections. ">
            <h2> Modify actual computational connections </h2>
            <p>
               Target’s  <code>{rewire.targetHandle}</code>  Reconnect to.  <code>{rewire.sourceHandle}</code>
              . 
            </p>
            <p> Connection modifies the corresponding function expression; units, dependencies, and cycles are then rechecked . </p>
            <label>
               After modification 
              <select value={restart} onChange={(e) => setRestart(e.target.value)}>
                <option value="all"> Full recalculation </option>
                <option value="current"> Recalculate from current day </option>
              </select>
            </label>
            <div className="row-buttons">
              <button
                className="primary"
                disabled={busy}
                onClick={() => void act(() => applyConnection(true))}
              >
                 Apply connections and continue simulation. 
              </button>
              <button disabled={busy} onClick={() => void act(() => applyConnection(false))}>
                 Apply connections only 
              </button>
              <button onClick={() => setRewire(null)}> Cancel </button>
            </div>
          </section>
        </div>
      )}
    </div></MathProvider>
  );
}
