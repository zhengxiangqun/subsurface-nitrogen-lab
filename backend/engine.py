""" Dependency-graph-driven per-module computation, transactional daily state updates, and pausing / Revert . """
from __future__ import annotations
import copy
import math
import re
import threading
import time
from datetime import datetime, timezone
from .default_model import INPUT_FIELDS, default_definition, demo_forcing
from .expressions import Expression, FormulaError


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


class ModelError(ValueError):
    pass


class CompiledModel:
    def __init__(self, definition):
        from .plant_management import validate_definition
        try:validate_definition(definition)
        except (ValueError,KeyError,TypeError) as exc:raise ModelError('Plant calendar: '+str(exc)) from exc
        self.definition = copy.deepcopy(definition)
        self.producers, self.variables, self.expressions, self.dependencies = {}, {}, {}, {}
        if definition.get('schema_version') != 1:
            raise ModelError(' Model format version must be 1')
        models = {m['id'] for m in definition['models']}
        if not 1 <= len(definition['nodes']) <= 150:
            raise ModelError(' Number-of-modules range for calculation 1 ~ 150')
        self.fields = definition.get('input_fields', INPUT_FIELDS)
        if len(self.fields)>60 or len({f['key'] for f in self.fields})!=len(self.fields):
            raise ModelError(' Maximum number of driver variables 60 Item names must be unique ')
        if not {f['key'] for f in INPUT_FIELDS} <= {f['key'] for f in self.fields}:
            raise ModelError(' Basic driving variables cannot be deleted ')
        for field in self.fields:
            if not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,63}',field['key']) or field['key'].startswith(('p_','st_')):
                raise ModelError(' Invalid driver variable name or parameter used / State prefix ')
            if not finite(field['min']) or not finite(field['max']) or field['min']>field['max']:
                raise ModelError(' Invalid driver variable range ')
        external = {f['key']: dict(f, kind='forcing') for f in self.fields}
        external.update({key: dict(v, kind='parameter') for key, v in definition['parameters'].items()})
        external.update({key: dict(v, kind='state') for key, v in definition['states'].items()})
        external.update(pi=dict(label=' Pi ', unit='1', kind='constant'),
                        initial_n=dict(label=' Initial physical nitrogen stock ', unit='g N', kind='constant'),
                        initial_cod=dict(label='Initial physical COD stock',unit='g COD',kind='constant'))
        for key, meta in {**definition['parameters'], **definition['states']}.items():
            prefix='p_' if key in definition['parameters'] else 'st_'
            if not key.startswith(prefix) or not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,63}',key):
                raise ModelError(' Parameters / State variable names must correspond appropriately p_/st_ Prefix : '+key)
            if meta.get('model') not in models:
                raise ModelError(' Parameters / The model to which the state belongs does not exist : '+key)
            if not finite(meta['value']):
                raise ModelError(' Initial value must be finite : ' + key)
            if key.startswith('p_') and not meta['min'] <= meta['value'] <= meta['max']:
                raise ModelError(' Parameter Out of Range : ' + key)
            if key.startswith('st_') and meta['value'] < 0:
                raise ModelError(' Initial state value cannot be negative : ' + key)
            if key.startswith('st_cum_') and meta['value'] != 0:
                raise ModelError(' Initial cumulative quantity must be 0;  Nitrogen inventory already exists—please specify pond, sludge, or soil physical inventory : '+key)
        self.variables.update(external)
        self.nodes = {}
        for node in definition['nodes']:
            key = node['id']
            if not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,63}', key) or key in self.nodes:
                raise ModelError(' Module ID Invalid or duplicate : ' + str(key))
            if node['model'] not in models or not 1 <= len(node['outputs']) <= 40:
                raise ModelError(' Module’s parent model or output count is invalid : ' + key)
            self.nodes[key] = node
            for variable, meta in node['outputs'].items():
                if not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,63}', variable) or variable in self.variables:
                    raise ModelError(' Invalid or duplicate output variable : ' + variable)
                self.producers[variable] = key
                self.variables[variable] = dict(meta, producer=key, model=node['model'])
                self.expressions[variable] = Expression(meta['expr'])
        self.edges = []
        self.output_order = {}
        for key, node in self.nodes.items():
            deps = set()
            out_remaining = dict(node['outputs'])
            out_order = []
            while out_remaining:
                ready = [v for v in out_remaining if not (self.expressions[v].dependencies & set(out_remaining))]
                if not ready:
                    raise ModelError(' Internal formula circular dependency within module : ' + key)
                for v in ready:
                    out_order.append(v)
                    del out_remaining[v]
            self.output_order[key] = out_order
            for variable in node['outputs']:
                for dependency in self.expressions[variable].dependencies:
                    if dependency not in self.variables:
                        raise ModelError(f'{key}.{variable}  Used unconnected variables : {dependency}')
                    if dependency not in node['outputs']:
                        deps.add(dependency)
            self.dependencies[key] = sorted(deps)
            self.edges.extend(dict(source=self.producers.get(dep, '__inputs'), target=key, variable=dep,
                                   unit=self.variables[dep]['unit']) for dep in sorted(deps))
        remaining = set(self.nodes)
        self.order = []
        # 保持定义文件顺序；只在所有依赖都可用时调度。
        while remaining:
            ready = [key for key in self.nodes if key in remaining and
                     not any(self.producers.get(v) in remaining for v in self.dependencies[key])]
            if not ready:
                raise ModelError(' Module connections form same-day loops. For inter-day feedback, connect st_ State variable . ')
            for key in ready:
                self.order.append(key)
                remaining.remove(key)
        from .subdaily import compile_domain
        compile_domain(self)
        if set(definition['states']) != set(definition['commits']):
            raise ModelError(' Each state must have a unique next-day update mapping ')
        for state, source in definition['commits'].items():
            if source not in self.producers or self.variables[source]['unit'] != self.variables[state]['unit']:
                raise ModelError(' State update variable missing or unit inconsistent : ' + state)
        if not all(s in definition['states'] for s in definition['mass_states']):
            raise ModelError(' Nitrogen Mass Balance State Does Not Exist ')
        required = {'gas_day', 'leach_day', 'crop_uptake', 'bottom_drain', 'actual_evap', 'actual_trans', 'soil_water_mm', 'water_new'}
        if not required <= self.producers.keys():
            raise ModelError(' Variables required for independent mass-balance check missing : ' + ','.join(sorted(required-self.producers.keys())))
        for values in definition['model_outputs'].values():
            if any(v not in self.producers for v in values):
                raise ModelError(' Model output pin has no corresponding computational module ')
        p = {k: v['value'] for k, v in definition['parameters'].items()}
        if not 0 <= p['p_theta_r'] < p['p_theta_wp'] < p['p_theta_fc'] < p['p_theta_s'] <= 1:
            raise ModelError(' Water content must satisfy: residual  <  Wilting  <  Field capacity  <  Saturated ')
        if 'p_root_initial' in p and (p['p_root_initial'] > p['p_root_max'] or p['p_min_canopy'] > p['p_max_canopy']):
            raise ModelError(' Initial root depth or canopy exceeds maximum value ')
        ancestors = set()
        frontier = list(definition['commits'].values()) + sum(definition['model_outputs'].values(), [])
        while frontier:
            v = frontier.pop()
            if v in ancestors:
                continue
            ancestors.add(v)
            if v in self.expressions:
                frontier.extend(self.expressions[v].dependencies)
        self.warnings = [f'{v}  No state update or model output connected yet ' for v in self.producers if v not in ancestors]
        self.unconnected_parameters = [v for v in definition['parameters'] if v not in ancestors]
        self.unconnected_inputs = [f['key'] for f in self.fields if f['key'] not in ancestors]
        self.parameter_connections={}
        final=set(sum(definition['model_outputs'].values(),[]))
        for parameter in definition['parameters']:
            touched={parameter}
            changed=True
            while changed:
                changed=False
                for variable, expression in self.expressions.items():
                    if variable not in touched and expression.dependencies & touched:
                        touched.add(variable)
                        changed=True
            direct=[v for v,e in self.expressions.items() if parameter in e.dependencies]
            self.parameter_connections[parameter]=dict(
                direct_nodes=list(dict.fromkeys(self.producers[v] for v in direct)),
                direct_outputs=direct, final_outputs=sorted(touched&final),
                next_states=[k for k,v in definition['commits'].items() if v in touched],
                connected=parameter in ancestors)
        self.warnings += [v+'  Parameter Not Yet Connected to Final Calculation Chain ' for v in self.unconnected_parameters]
        self.warnings += [v+'  Driver pin not yet connected to the final calculation chain ' for v in self.unconnected_inputs]

    def graph(self):
        return dict(order=self.order, edges=self.edges, dependencies=self.dependencies,
                    variables=self.variables, producers=self.producers, warnings=self.warnings,
                    parameter_connections=self.parameter_connections,
                    connection_check=dict(parameters_total=len(self.parameter_connections),
                                          parameters_connected=len(self.parameter_connections)-len(self.unconnected_parameters),
                                          unconnected_parameters=self.unconnected_parameters,
                                          unconnected_inputs=self.unconnected_inputs,
                                          output_origins={v:self.producers[v] for v in sum(self.definition['model_outputs'].values(),[])},
                                          ready=not(self.unconnected_parameters or self.unconnected_inputs)),
                    output_dependencies={k: sorted(v.dependencies) for k, v in self.expressions.items()})


def validate_forcing(rows, start=1, fields=None):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 3660:
        raise ModelError(' Data must be... 1 ~ 3660 Daily row records ')
    if fields and any(f['key']=='bw_q_l_d' for f in fields):
        from .septic import prepare_rows
        rows=prepare_rows(rows)
    clean = []
    for index, row in enumerate(rows):
        record = {}
        for field in fields or INPUT_FIELDS:
            key = field['key']
            value = row.get(key, field['default'])
            if not finite(value) or not field['min'] <= value <= field['max']:
                raise ModelError(f' No. {index+1} Row  {field["label"]}  Missing, non-finite, or out-of-range value  ({field["min"]} ~ {field["max"]} {field["unit"]}) ')
            record[key] = float(value)
        if record['day'] != start + index:
            raise ModelError(f' Day indices must be consecutive: Day  {index+1} Rows should be {start+index}')
        record['day'] = int(record['day'])
        if record.get("nh4_mg_l",0)+record.get("no3_mg_l",0)>record["tn_mg_l"]+1e-10:
            raise ModelError("NH4-N + NO3-N must not exceed TN / 铵态氮与硝态氮之和不能超过总氮")
        clean.append(record)
    if fields and any(f['key']=='bw_q_l_d' for f in fields):
        from .septic import validate_rows
        validate_rows(clean)
    return clean


class Session:
    def __init__(self, definition=None, forcing=None, start_worker=True):
        self.lock = threading.RLock()
        self.model = CompiledModel(definition or default_definition())
        self.forcing = validate_forcing(demo_forcing() if forcing is None else forcing,fields=self.model.fields)
        self.dataset_name = ' Synthetic example-driven (not calibrated) ) '
        self.running = False
        self.closed = False
        self.delay = .15
        self.breakpoints = set()
        self.skip_break_once = None
        self.revision = 1
        self.events = []
        self.baseline = []
        self.reset()
        if start_worker:
            threading.Thread(target=self._worker, daemon=True, name='nitrogen-graph').start()

    def log(self, message):
        self.events.append(dict(time=datetime.now(timezone.utc).isoformat(), message=message))
        self.events = self.events[-80:]

    def reset(self):
        with self.lock:
            self.running = False
            self.state = {k: v['value'] for k, v in self.model.definition['states'].items()}
            self.initial_n = sum(self.state[s] for s in self.model.definition['mass_states'])
            self.initial_cod=sum(v for k,v in self.state.items() if self.model.definition['states'][k]['unit']=='g COD' and not k.startswith('st_cum_'))
            self.subdaily_run=None
            self.completed = 0
            self.node_index = 0
            self.context = {}
            self.trace = {}
            self.history = []
            self.revision_definitions = {}
            self.last_node = None
            self.error = None
            self.last_balance = 0.
            self.skip_break_once = None
            self.log(' Reset; awaiting stepwise (per-module or daily) or continuous execution . ')

    def _prepare_day(self):
        self.context = {**self.forcing[self.completed], **self.state,
                        **{k: v['value'] for k, v in self.model.definition['parameters'].items()},
                        'pi': math.pi, 'initial_n': self.initial_n}
        if self.model.subdaily:self.context['initial_cod']=self.initial_cod

    def _commit(self, values):
        new = {key: values[source] for key, source in self.model.definition['commits'].items()}
        for key, v in new.items():
            if not finite(v) or v < -1e-8:
                raise ModelError(f' State {key} Negative or invalid : {v};  Not submitted today ')
        if self.model.definition.get('septic'):
            raw=self.forcing[self.completed]
            cod_before=sum(self.state[f'st_tank{i}_cod'] for i in range(1,4))
            cod_input=sum(raw[p+'_q_l_d']*raw[p+'_cod_mg_l']/1000 for p in ('bw','gw'))
            cod_after=sum(new[f'st_tank{i}_cod']+values[f'cod_gas_{i}'] for i in range(1,4))+values['distribution_cod']
            if abs(cod_before+cod_input-cod_after)>1e-6:raise ModelError('Independent pretreatment COD balance failed')
            for key in ('pretreatment_n_residual','pretreatment_cod_residual'):
                if abs(values[key])>1e-6:raise ModelError('Pretreatment balance failed: '+key)
        if self.model.subdaily:
            old_cod=sum(self.state[k] for k in ('st_tank1_cod','st_tank2_cod','st_tank3_cod','st_soil_cod'))
            new_cod=sum(new[k] for k in ('st_tank1_cod','st_tank2_cod','st_tank3_cod','st_soil_cod'))
            cod_error=old_cod+values['cod_input_day']-new_cod-values['cod_loss_day']-values['cod_divert_day']
            if abs(cod_error)>1e-6:raise ModelError('Independent whole-system daily COD balance failed')
            for suffix,amount in [('input',values['cod_input_day']),('loss',values['cod_loss_day']),('divert',values['cod_divert_day'])]:
                if abs(new['st_cum_cod_'+suffix]-self.state['st_cum_cod_'+suffix]-amount)>1e-6:raise ModelError('Independent cumulative COD ledger failed: '+suffix)
            expected=self.initial_cod+new['st_cum_cod_input']-new_cod-new['st_cum_cod_loss']-new['st_cum_cod_divert']
            if abs(values['system_cod_residual']-expected)>1e-6:raise ModelError('Reported whole-system COD residual differs from physical inventory')
        old_stock = sum(self.state[s] for s in self.model.definition['mass_states'])
        stock = sum(new[s] for s in self.model.definition['mass_states'])
        raw = self.forcing[self.completed]
        raw_n = raw['q_l_d'] * raw['tn_mg_l'] / 1000
        managed=bool(self.model.definition.get('plant_management'))
        if managed:
            from .plant_management import raw_planting_n
            seed_n=raw_planting_n(self.model.definition,raw['day'],self.state)
            export_n=values['harvest_export_n']
        else:seed_n=0.;export_n=values['crop_uptake']
        error = math.fsum((old_stock,raw_n,seed_n,-stock,-values['gas_day'],-values['leach_day'],-export_n,-values.get('diverted_n',0)))
        raw_water_mm = (raw['q_l_d'] + raw['extra_water_l_d']) / self.model.definition['parameters']['p_area']['value']
        water_error = self.state['st_soil_water'] + raw_water_mm + raw['rain_mm'] - values['actual_evap'] - values['actual_trans'] - values['bottom_drain'] - new['st_soil_water'] - values.get('diverted_water_l_d',0)/self.model.definition['parameters']['p_area']['value']
        n_tolerance = 1e-6 + 64*math.ulp(max(1.,old_stock,raw_n,stock))
        water_tolerance = 1e-7 + 64*math.ulp(max(1.,raw_water_mm,self.state['st_soil_water']))
        if abs(error) > n_tolerance or abs(water_error) > water_tolerance:
            raise ModelError(f' Independent conservation check failed: nitrogen residual {error:.6g} g N,  Water residual {water_error:.6g} mm;  Not submitted today ')
        if any(values[k] < -1e-8 for k in ('gas_day', 'leach_day', 'crop_uptake', 'bottom_drain', 'actual_evap', 'actual_trans')):
            raise ModelError(' Outgoing flux is negative; not submitted today ')
        if managed:
            expected_ledger=math.fsum((self.initial_n,new['st_cum_input'],new['st_cum_plant_input'],-stock,-new['st_cum_harvest'],-new['st_cum_gas'],-new['st_cum_leach'],-new.get('st_cum_diverted',0)))
            if abs(values['n_residual']-expected_ledger)>n_tolerance:raise ModelError('Reported cumulative ledger differs from physical inventories')
            plant_error=math.fsum((self.state['st_plant_n'],seed_n,values['crop_uptake'],-new['st_plant_n'],-values['plant_litter_n'],-values['plant_replaced_n'],-values['harvest_export_n'],-values['harvest_residue_n']))
            if abs(plant_error)>n_tolerance or abs(values['planting_n']-seed_n)>n_tolerance:raise ModelError('Independent plant inventory/transplant boundary failed; day not committed')
            for key in ('planting_n','harvest_export_n','harvest_residue_n','plant_litter_n','plant_replaced_n'):
                if values[key]<-1e-8:raise ModelError('Negative physical plant transfer: '+key)
            for state_key,amount in [('st_cum_harvest',values['harvest_export_n']),('st_cum_plant_input',seed_n),('st_cum_residue',values['plant_litter_n']+values['plant_replaced_n']+values['harvest_residue_n'])]:
                expected=self.state[state_key]+amount
                if abs(new[state_key]-expected)>1e-6+64*math.ulp(max(1.,abs(expected))):raise ModelError('Independent plant cumulative ledger failed: '+state_key)
        if self.model.definition.get('water_management'):
            if min(values['diverted_n'],values['diverted_water_l_d'],values['soil_no_in'],values['application_fraction']) < -1e-8 or values['application_fraction']>1+1e-10:
                raise ModelError('Invalid physical allocation fraction or diverted flux')
            for key,amount in [('st_cum_diverted',values['diverted_n']),('st_cum_applied_n',values['applied_n']),('st_cum_diverted_water',values['diverted_water_l_d']),('st_cum_applied_water',values['soil_water_mm']*self.model.definition['parameters']['p_area']['value'])]:
                if abs(new[key]-self.state[key]-amount)>1e-6+64*math.ulp(max(1.,abs(new[key]))):raise ModelError('Independent allocation ledger failed: '+key)
        expected_input = self.state['st_cum_input'] + raw_n
        for state_key, expected in [('st_cum_input', expected_input),
                                    ('st_cum_crop', self.state['st_cum_crop']+values['crop_uptake']),
                                    ('st_cum_leach', self.state['st_cum_leach']+values['leach_day']),
                                    ('st_cum_gas', self.state['st_cum_gas']+values['gas_day'])]:
            if abs(new[state_key]-expected) > 1e-6+64*math.ulp(max(1.,abs(expected))):
                raise ModelError(' Cumulative accounting inconsistent with independent calculation : ' + state_key)
        self.state = new
        if str(self.revision) not in self.revision_definitions:
            self.revision_definitions[str(self.revision)]=copy.deepcopy(self.model.definition)
        self.last_balance = error
        self.history.append({**values, 'day':raw['day'], 'revision':self.revision,
                             'engine_n_residual':error, 'engine_water_residual':water_error})
        self.completed += 1
        self.node_index = 0
        if self.completed == len(self.forcing):
            self.running = False
            self.log(f' All {self.completed} Day calculation completed . ')

    def _step(self):
        if self.completed >= len(self.forcing):
            self.running = False
            return False
        if self.node_index == 0 and not (self.subdaily_run and not self.subdaily_run.done and self.subdaily_run.day==self.completed+1):
            self._prepare_day()
        key = self.model.order[self.node_index]
        node = self.model.nodes[key]
        subdaily=self.model.subdaily
        grouped=bool(subdaily and key in subdaily['members'])
        if grouped:
            from .subdaily import SubdailyRun
            if self.subdaily_run is None or self.subdaily_run.day!=self.completed+1 or self.subdaily_run.done:self.subdaily_run=SubdailyRun(self.model,self.context)
            self.subdaily_run.before(key,self.context)
        before = self.context.copy()
        local = dict(before)
        outputs = {}
        try:
            for variable in self.model.output_order[key]:
                outputs[variable] = self.model.expressions[variable].evaluate(local)
                local[variable] = outputs[variable]
            substep=self.subdaily_run.index+1 if grouped else None
            if grouped:self.subdaily_run.after(key,local)
            if self.node_index == len(self.model.order) - 1:
                # 整日提交前检查；失败时保留上一日物理 State 。
                self._commit(local)
            elif grouped and key==subdaily['members'][-1] and not self.subdaily_run.done:
                self.node_index=subdaily['start']
            else:
                self.node_index += 1
            self.context = local
            self.last_node = key
            self.trace[key] = dict(day=int(local['day']), revision=self.revision,
                                   inputs={v: before[v] for v in self.model.dependencies[key]}, outputs=outputs,
                                   sequence=self.model.order.index(key)+1,**(dict(substep=substep,total_substeps=subdaily['steps'],time_domain='septic_substep') if grouped else {}))
            self.error = None
            return True
        except (FormulaError, ModelError, KeyError) as exc:
            self.running = False
            self.error = dict(node=key, day=self.completed+1, message=str(exc))
            self.log(f' No. {self.completed+1} day, module {node["title"]} Stop : {exc}')
            return False

    def control(self, action, value=None):
        with self.lock:
            if action in ('run','step_node','step_day') and (self.model.unconnected_parameters or self.model.unconnected_inputs):
                raise ModelError(' Following parameters / Driver pin not yet connected to the calculation chain : '+', '.join(self.model.unconnected_parameters+self.model.unconnected_inputs))
            if action == 'run':
                if self.error:
                    raise ModelError(' Correct errors or reset before proceeding. ')
                self.running = self.completed < len(self.forcing)
                self.skip_break_once = (self.completed, self.node_index)
            elif action == 'pause':
                self.running = False
                self.log(' Paused at computational module boundary; all displayed values retained . ')
            elif action in ('step_node', 'step_day'):
                self.running = False
                if self.error:
                    raise ModelError(' Correct errors or reset before proceeding. ')
                day = self.completed
                self._step()
                if action == 'step_day':
                    while self.completed == day and not self.error and self.completed < len(self.forcing):
                        if not self._step():
                            break
            elif action == 'reset':
                self.reset()
            elif action == 'speed':
                if not finite(value) or not .005 <= value <= 3:
                    raise ModelError(' Module spacing range 0.005 ~ 3 Seconds ')
                self.delay = value
            elif action == 'breakpoints':
                if not isinstance(value, list) or any(v not in self.model.nodes for v in value):
                    raise ModelError(' Breakpoint module does not exist ')
                self.breakpoints = set(value)
            elif action == 'seek':
                if type(value) is not int or not 0 <= value <= len(self.history):
                    raise ModelError(' Can only revert to completed calendar days ')
                self.running = False
                self.subdaily_run=None
                kept = self.history[:value]
                self.state = {k: self.model.definition['states'][k]['value'] for k in self.state} if not kept else {k: kept[-1][v] for k,v in self.model.definition['commits'].items()}
                self.history = kept
                self.completed = value
                self.node_index = 0
                self.trace = {}
                self.context = dict(kept[-1]) if kept else {}
                if kept:
                    record=kept[-1]
                    historical=CompiledModel(self.revision_definitions.get(str(record['revision']),self.model.definition))
                    self.trace={key:dict(day=int(record['day']),revision=int(record['revision']),
                                        inputs={v:record[v] for v in historical.dependencies[key]},
                                        outputs={v:record[v] for v in historical.nodes[key]['outputs']},
                                        sequence=index+1) for index,key in enumerate(historical.order)}
                self.last_node = None
                self.error = None
                self.log(f' Reverted to step {value} End of day; subsequent results cleared, recalculation possible from this state . ')
            else:
                raise ModelError(' Unknown control command ')
            return self.snapshot()

    def _worker(self):
        while not self.closed:
            wait = .05
            with self.lock:
                if self.running:
                    key = self.model.order[self.node_index]
                    marker = (self.completed, self.node_index)
                    if key in self.breakpoints and self.skip_break_once != marker:
                        self.running = False
                        self.log(' Breakpoint pause : ' + self.model.nodes[key]['title'])
                    else:
                        self.skip_break_once = None
                        self._step()
                    wait = self.delay/(self.model.subdaily['steps'] if self.model.subdaily and key in self.model.subdaily['members'] else 1)
            time.sleep(wait)

    def replace_definition(self, definition, restart='all'):
        compiled = CompiledModel(definition)
        with self.lock:
            clean_forcing=validate_forcing(self.forcing,fields=compiled.fields)
            self.running = False
            if restart not in ('all', 'current'):
                raise ModelError(' After modification, select either full recalculation or recalculation from current day ')
            if restart == 'current' and (definition['states'] != self.model.definition['states'] or
                                         definition['mass_states'] != self.model.definition['mass_states']):
                raise ModelError(' Recalculation from scratch is required upon initial state or nitrogen budget state change ')
            self.baseline = copy.deepcopy(self.history)
            self.model = compiled
            self.subdaily_run=None
            self.forcing = clean_forcing
            self.revision += 1
            self.breakpoints &= set(compiled.nodes)
            if restart == 'all':
                self.reset()
            else:
                self.node_index = 0
                self.context = {}
                self.trace = {}
                self.error = None
                self.last_node = None
                self._observe_completed()
            self.log(' Model revision applied; revision number ' + str(self.revision))
            return self.snapshot()

    def import_rows(self, rows, name, append=False):
        with self.lock:
            clean = validate_forcing(rows, len(self.forcing)+1 if append else 1, self.model.fields)
            if len(clean)+(len(self.forcing) if append else 0) > 3660:
                raise ModelError(' Total length must not exceed 3660 day ')
            self.running = False
            if append:
                self.forcing.extend(clean)
                self.log(f' Appended {len(clean)} Daily drivers; completion status retained . ')
            else:
                self.baseline = copy.deepcopy(self.history)
                self.forcing = clean
                self.reset()
            self.dataset_name = name
            return self.snapshot()

    def snapshot(self):
        with self.lock:
            return copy.deepcopy(dict(running=self.running, completed=self.completed, total=len(self.forcing),
                                      current_day=min(self.completed+1,len(self.forcing)), node_index=self.node_index,
                                      steps_per_day=len(self.model.order), next_node=self.model.order[self.node_index] if self.completed<len(self.forcing) else None,
                                      last_node=self.last_node, state=self.state, values=self.context, trace=self.trace,
                                      history=self.history, error=self.error, breakpoints=sorted(self.breakpoints),
                                      revision=self.revision, delay=self.delay, dataset_name=self.dataset_name,
                                      driver=self.forcing[min(self.completed,len(self.forcing)-1)],
                                      events=self.events[-12:], baseline=[{k:r.get(k) for k in ('day','cum_crop','cum_leach','cum_gas','stock_new')} for r in self.baseline],
                                      last_balance=self.last_balance,subdaily=self.subdaily_run.snapshot(self.context) if self.subdaily_run else None))

    def export_case(self):
        with self.lock:
            return dict(schema_version=1, definition=self.model.definition, forcing=self.forcing,
                        dataset_name=self.dataset_name, revision=self.revision,
                        trajectory=dict(history=self.history,revision_definitions=self.revision_definitions,
                                        scope='Committed days only; partial module steps restart at the current day boundary'))

    def restore_trajectory(self,case):
        try:return self._restore_trajectory(case)
        except ModelError:raise
        except (KeyError,TypeError,ValueError,AttributeError,OverflowError) as exc:
            raise ModelError('Invalid archived trajectory: '+str(exc)) from exc

    def _observe_completed(self):
        if not self.history:return
        record=self.history[-1]
        historical=CompiledModel(self.revision_definitions.get(str(record['revision']),self.model.definition))
        self.context=dict(record)
        self.trace={key:dict(day=int(record['day']),revision=int(record['revision']),
                            inputs={v:record[v] for v in historical.dependencies[key]},
                            outputs={v:record[v] for v in historical.nodes[key]['outputs']},
                            sequence=index+1,aggregation_scope='daily_aggregate') for index,key in enumerate(historical.order)}
        run=self.subdaily_run
        if run and run.done and run.day==record['day']:
            step=run.history[-1]
            for key in run.spec['members']:
                self.trace[key]=dict(day=run.day,revision=int(record['revision']),sequence=historical.order.index(key)+1,inputs={v:step.get(v,record.get(v)) for v in historical.dependencies[key]},outputs={v:step[v] for v in historical.nodes[key]['outputs']},substep=run.index,total_substeps=run.spec['steps'],time_domain='septic_substep',aggregation_scope='substep')

    def _restore_trajectory(self,case):
        """Recompute every archived day with its own definition; reject altered archives."""
        archive=case.get('trajectory',{})
        records=archive.get('history',[])
        versions=archive.get('revision_definitions',{})
        if not isinstance(records,list) or len(records)>len(case['forcing']):
            raise ModelError('Invalid trajectory length')
        first=versions.get(str(records[0]['revision'])) if records else case['definition']
        if first is None:raise ModelError('Missing historical model definition')
        candidate=Session(first,case['forcing'],start_worker=False)
        candidate.revision=int(records[0]['revision']) if records else int(case.get('revision',1))
        for index,expected in enumerate(records):
            revision=int(expected['revision'])
            if revision!=candidate.revision:
                if str(revision) not in versions:raise ModelError('Missing historical model revision')
                candidate.replace_definition(versions[str(revision)],'current')
                candidate.revision=revision
            while candidate.completed<=index:
                if not candidate._step():raise ModelError('Archived trajectory cannot be recomputed: '+str(candidate.error))
            actual=candidate.history[-1]
            if actual.keys()!=expected.keys() or any(not finite(value) or not math.isclose(actual[key],value,rel_tol=1e-11,abs_tol=1e-8) for key,value in expected.items()):
                raise ModelError('Archived trajectory differs from recomputation at day '+str(index+1))
        current_revision=int(case.get('revision',candidate.revision))
        if candidate.model.definition!=case['definition']:
            candidate.replace_definition(case['definition'],'current')
        candidate.revision=current_revision
        candidate._observe_completed()
        with self.lock:
            for key in ('model','forcing','state','initial_n','initial_cod','subdaily_run','completed','node_index','context','trace','history','last_node','error','last_balance','revision','revision_definitions'):
                setattr(self,key,getattr(candidate,key))
            self.running=False
            self.dataset_name=case.get('dataset_name','Imported reproducible trajectory')
            self.breakpoints &= set(self.model.nodes)
        return self.snapshot()
