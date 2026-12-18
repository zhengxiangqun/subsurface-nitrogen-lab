export type Meta = {
  aggregation?: "sum"|"last";
  label: string;
  unit: string;
  kind?: string;
  producer?: string;
  model?: string;
  value?: number;
  min?: number;
  max?: number;
  expr?: string;
};
export type Process = {
  time_domain?: string;
  id: string;
  model: string;
  title: string;
  function: string;
  description: string;
  principle: string;
  outputs: Record<string, Meta & { expr: string }>;
};
export type ModelInfo = {
  id: string;
  title: string;
  reference: string;
  description: string;
  principle: string;
  equations: string[];
  assumptions: string[];
  source_url: string;
};
export type PlantManagement = {version:number;origin_date:string;language:string;rows:{id:string;plant:string;name:string;kind:string;parameters:Record<string,string>;traits:Record<string,string>;cuts:Record<string,string>[]}[]};
export type Definition = {
  septic?: {version:number;ratio:number[];grey_entry:number;scope:string;exchange_scheme?:string;subdaily?:{version:number;steps_parameter:string}};
  plant_management?: PlantManagement;
  water_management?: {version:number;language:string;parameters:Record<string,string>;scope:string};
  schema_version: number;
  name: string;
  scope: string;
  input_fields: Field[];
  models: ModelInfo[];
  parameters: Record<string, Meta & { value: number; min: number; max: number }>;
  states: Record<string, Meta & { value: number }>;
  nodes: Process[];
  commits: Record<string, string>;
  mass_states: string[];
  model_outputs: Record<string, string[]>;
  output_nodes: string[];
  layout: Record<string, { x: number; y: number }>;
};
export type Trace = {
  substep?:number;total_substeps?:number;time_domain?:string;
  day: number;
  revision: number;
  sequence: number;
  inputs: Record<string, number>;
  outputs: Record<string, number>;
};
export type SubdailySnapshot={day:number;completed_substeps:number;total_substeps:number;complete:boolean;history:Record<string,number>[];profile:Record<string,number|null>[]|null;working_state:Record<string,number>};
export type Snapshot = {
  subdaily?:SubdailySnapshot|null;
  running: boolean;
  completed: number;
  total: number;
  current_day: number;
  node_index: number;
  steps_per_day: number;
  next_node: string | null;
  last_node: string | null;
  state: Record<string, number>;
  values: Record<string, number>;
  trace: Record<string, Trace>;
  history: Record<string, number>[];
  error: null | { node: string; day: number; message: string };
  breakpoints: string[];
  revision: number;
  delay: number;
  dataset_name: string;
  driver: Record<string, number>;
  events: { time: string; message: string }[];
  baseline: Record<string, number>[];
  last_balance: number;
};
export type Graph = {
  order: string[];
  edges: { source: string; target: string; variable: string; unit: string }[];
  dependencies: Record<string, string[]>;
  variables: Record<string, Meta>;
  producers: Record<string, string>;
  output_dependencies: Record<string, string[]>;
  warnings: string[];
  parameter_connections: Record<
    string,
    {
      direct_nodes: string[];
      direct_outputs: string[];
      final_outputs: string[];
      next_states: string[];
      connected: boolean;
    }
  >;
  connection_check: {
    parameters_total: number;
    parameters_connected: number;
    unconnected_parameters: string[];
    unconnected_inputs: string[];
    output_origins: Record<string, string>;
    ready: boolean;
  };
};
export type Field = {
  required?:boolean;
  derived?:boolean;
  key: string;
  label: string;
  unit: string;
  default: number | null;
  min: number;
  max: number;
};
export type Bootstrap = {
  token: string;
  definition: Definition;
  graph: Graph;
  fields: Field[];
  snapshot: Snapshot;
  root: string;
};
export type Mapping = Record<string, { column: string; scale: number; offset: number }>;
export type ImportPreview = {
  sheet_name?: string | null;
  upload_id: string;
  filename: string;
  columns: string[];
  rows: number;
  preview: Record<string, number | string | null>[];
  suggested: Mapping;
};
export type IsolationSpec = {
  kind: 'model' | 'node';
  id: string;
  title: string;
  revision: number;
  nodes: string[];
  inputs: { key: string; meta: Meta; value: number | null }[];
  outputs: Record<string, Meta>;
};
export type IsolationResult = {
  kind: string;
  id: string;
  title: string;
  revision: number;
  inputs: Record<string, number>;
  outputs: Record<string, number>;
  trace: Record<
    string,
    { title: string; inputs: Record<string, number>; outputs: Record<string, number> }
  >;
  balances: Record<string, number>;
  main_session_unchanged: boolean;
};
