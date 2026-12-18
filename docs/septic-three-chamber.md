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

Pool TN and effluent TN are separate outputs. `tank_tn_3` is the committed liquid inventory divided by chamber-3 volume. `third_effluent_tn` is the day's exported N divided by chamber-3 flow, before supplemental nitrogen-free water. `effluent_tn` includes that supplemental water. Version 2 uses a backward-Euler mixed-outflow balance: its step outflow TN equals end-of-step tank TN whenever water flows. This is a time-discrete flux concentration, not an exact daily average. With no supplemental water, a flowing proportional allocation branch has the same concentration. At zero applied water, concentration is undefined and the interface shows no application.

The independent engine checks N and water for the whole system and COD across pretreatment. The bidirectional Richards mode separately carries upstream tank/sludge inventory and upstream gaseous N; it does not attribute that gas to soil reactions.

## Approximation and evidence

Version 2 uses split daily reactions and **implicit mixed outflow**. For available post-reaction mass A and time step Δt=1 day, M_new=A/(1+QΔt/V) and M_out=(QΔt/V)M_new. The exchange fraction is QΔt/(V+QΔt). This conserves mass and uses the same mixed concentration for the retained liquid and step outflow. A constant-volume mixed-reactor balance is described in the [TU Dresden CFSTR teaching notes](https://wwwpub.zih.tu-dresden.de/~kneis/teaching/sysan/03_stirredTankReactor/03_stirredTankReactor.html). It is not a continuous stirred-reactor integration or full ADM1. A continuously supplied or strongly variable high-flow installation requires residence-time and time-step validation. Fixed full tanks, equal effective depths, zero aerobic reactions in chambers 2/3 and the chamber-1 oxygen budget are explicit design boundaries; field DO/ORP, flow, temperature and active volume are needed to test them. The model does not resolve dynamic DO, DNRA, microbial biomass, methane or acid/base equilibrium. Upstream gaseous N is total N, without an N2/N2O split.

Organic-N ammonification under aerobic or anaerobic conditions and oxygen-dependent nitrification are consistent with the process descriptions in the [US EPA onsite wastewater design manual](https://www.epa.gov/sites/default/files/2015-06/documents/septic_1980_osdm_all.pdf). That source does not calibrate the example rates used here.

`scripts/validate_septic.py` reads no field files. It retains eight artificial annual cases and a 365-day bidirectional Richards run in timestamped `validation/septic` folders. Cases cover seasonal/cold/warm operation, greywater-only and blackwater-only routing, zero COD, zero oxygen and greywater pulses. Tests cover missing inputs, wrong sample boundary, species sums, oxygen/COD caps, nitrate inventory, actual third-chamber routing, isolated functions, editing, seek/replay, input imports, API isolation/apply and whole-system balances. These checks establish software and ledger behavior, not field prediction accuracy.

## Archived version 1 exchange

Version 1 first mixed and reacted a daily pulse, then exported fraction `1-exp(-Q/V)` while retaining a fixed-volume pool. This yields C_out/C_end=(exp(Q/V)-1)/(Q/V); at Q/V=0.5 the ratio is 1.29744. It was not suitable for the intended full-tank continuous-flow display. Use the explicit upgrade button to migrate generated v1 exchanges and replay to the same paused day. Custom exchange/outlet expressions are refused for manual review; custom reaction expressions are preserved. Original results remain a baseline and must not be silently relabelled as v2 results.

`field_tn` is now a separate connected output from the actual allocated N mass and water, not the pre-allocation mixture label. A same-day panel uses committed history for pool, effluent and leach-field TN; partial module values do not mix with prior-day stocks. Transport tests include passive-CSTR refinement, high/low turnover, zero flow, proportional diversion, clean-water dilution and no application.

## Explicit subdaily upgrade (version 3)

See [continuous subdaily integration](septic-subdaily.md) for the executable time domain, distinct daily-mean/instantaneous outlet definitions and synthetic refinement. Earlier v1/v2 results above remain historical evidence.
