# Explicit three-chamber and greywater routing

Open **Septic tank and greywater routing** (`#septic`). The new mode is opt-in; archived definitions are not silently migrated.

```
Raw toilet blackwater → chamber 1 → chamber 2 → chamber 3 → allocation → soil/plant
                                              ↑
                                         separate greywater
```

The equal-effective-depth design uses liquid volumes 2:1:3. Enter total effective liquid volume explicitly. Chambers 1 and 2 pass blackwater flow; chamber 3 passes blackwater plus greywater. Geometry is an ordinary editable function node. The scene uses the same volumes and directs its greywater line into chamber 3.

Chamber 1 has facultative reactions. An explicitly supplied available oxygen budget is shared by aerobic COD oxidation and ammonium nitrification. Chambers 2 and 3 have no aerobic nitrification. All chambers have organic-N hydrolysis, nitrate storage, COD-limited anoxic nitrate reduction, anaerobic COD decay and liquid exchange. Sludge N remains inventory; gaseous N is an explicit system export. Greywater is not added a second time after chamber 3. Nitrate no longer bypasses these chambers.

Each stream requires Q, TN, NH4-N, NO3-N and COD. Each chamber requires liquid temperature. Blank values are rejected; an unknown nitrate concentration is not zero. Aggregate legacy Q and concentrations are derived from the separate streams, including when importing CSV/XLSX. The first-chamber boundary must explicitly be raw toilet blackwater. Measured chamber-3 effluent or final treatment-plant effluent cannot be fed into chamber 1 as raw blackwater.

The form supports daily entries, explicitly selected constant inputs, JSON import/download, an isolated full-period run and apply-then-pause. The synthetic-example button fills an artificial 365-day example and labels it as such. The main session is unchanged by the isolated calculation. Once applied, all original graph wiring, function editing, model/function isolation, pause, step, seek, calendar, curves and export controls remain available. Use the graph and driver import controls for subsequent edits.

Pool TN and effluent TN are separate outputs. `tank_tn_3` is the committed liquid inventory divided by chamber-3 volume. `third_effluent_tn` is the day's exported N divided by chamber-3 flow, before supplemental nitrogen-free water. `effluent_tn` includes that supplemental water. These values can differ during daily pulse operation.

The independent engine checks N and water for the whole system and COD across pretreatment. The bidirectional Richards mode separately carries upstream tank/sludge inventory and upstream gaseous N; it does not attribute that gas to soil reactions.

## Approximation and evidence

This is an editable daily **pulse mixing → reaction → exchange** process model, with exchange fraction `1-exp(-Q/V)`. It is not a continuous stirred-reactor integration or full ADM1. A continuously supplied or strongly variable high-flow installation requires residence-time and time-step validation. Fixed full tanks, equal effective depths, zero aerobic reactions in chambers 2/3 and the chamber-1 oxygen budget are explicit design boundaries; field DO/ORP, flow, temperature and active volume are needed to test them. The model does not resolve dynamic DO, DNRA, microbial biomass, methane or acid/base equilibrium. Upstream gaseous N is total N, without an N2/N2O split.

Organic-N ammonification under aerobic or anaerobic conditions and oxygen-dependent nitrification are consistent with the process descriptions in the [US EPA onsite wastewater design manual](https://www.epa.gov/sites/default/files/2015-06/documents/septic_1980_osdm_all.pdf). That source does not calibrate the example rates used here.

`scripts/validate_septic.py` reads no field files. It retains eight artificial annual cases and a 365-day bidirectional Richards run in timestamped `validation/septic` folders. Cases cover seasonal/cold/warm operation, greywater-only and blackwater-only routing, zero COD, zero oxygen and greywater pulses. Tests cover missing inputs, wrong sample boundary, species sums, oxygen/COD caps, nitrate inventory, actual third-chamber routing, isolated functions, editing, seek/replay, input imports, API isolation/apply and whole-system balances. These checks establish software and ledger behavior, not field prediction accuracy.
