# Plant calendars and physical nitrogen inventories — 17 December 2026

Open **Plants and cultivation calendar** (`#plants`). Select lettuce, spinach, bok choy, tomato, pepper, chive-type repeated cutting, perennial turf/herbs, ornamental shrubs, or a custom plant. These profiles are editable engineering examples, not cultivar calibrations.

Drag a crop bar to move the entire period and its cuts, its handles to change planting/end dates, and diamonds to move cuts. Date inputs and growing-duration inputs edit the same schedule. Planting dates generate actual conditional functions and connected parameter pins. Planned duration differs from the calculated thermal target: weather and growth conditions determine thermal development; reaching the annual target stops new growth until a new planting. The display reports the first target date actually calculated, not a guessed harvest date.

One managed plot supports 1–12 nonoverlapping periods and up to 12 cuts per period. Annuals clear at terminal harvest. Cut/regrow mode retains roots between cuts but clears at season end; use perennial mode for overwinter retention, including perennial chives. Perennials retain root/plant N during dormancy, restart seasonal thermal development at spring onset, and preserve permanent plant age. Traits and management type remain editable. No intercropping, multiple plot areas, organ-level remobilization, explicit fruit yield or local cultivar validation is implied.

Set simulation day 1 to the imported driver's actual starting date. Fixed 365-day repetition is explicit; it does not automatically track leap years. Use absolute dates and successive periods for leap-year or multiyear schedules. Changing the origin relabels driver-day dates; shift planting events to change their position relative to weather.

Use **Run this plan independently** to calculate the draft without changing the main session. **Apply calendar and recalculate (paused)** commits a verified new definition and recalculates every driver day; **Apply and start at day 1** enables normal step/run/pause. Invalid calendars or failed calculations leave the main session intact. Save/export cases before changing research scenarios. Formula edits and custom additional outputs survive calendar changes; durable period IDs keep existing pins associated with their original crops.

All new nodes use the ordinary restricted expression engine and expose formulas, principles, actual pins and curves. The rotation template has 33 function nodes, 204 executable outputs and 92 connected parameters. Formula notation renders all executable expressions plus two structural overview equations. Module/function isolation, rewiring, mathematical previews, breakpoints, rewind and archive replay are retained. Historical single-crop definitions remain reproducible.

## Physical accounting

Uptake moves N from soil into physical plant inventory; it is an internal flow. Wastewater and transplant N are external inputs. Harvest export, gas and leaching are external outputs. Natural turnover, replacement and harvest residues return to soil. Roots and unexported residues are retained in the total control volume. Harvest residue enters next-day organic storage to avoid a same-day dependency cycle.

`initial N + wastewater input + transplant input = soil/tank/sludge/plant stock + harvest export + gas + leaching`

`old plant N + transplant N + uptake = new plant N + turnover + replacement + harvest export + harvest residue`

The 2-D branch uses the same calendar events, growing root depth and demand, scaled to its declared area; it maintains its own soil/plant inventories and daily ledger. Its uptake cannot exceed its shared demand cap or available local N. It is a separate downstream control volume, so its stock and outputs are not added to the scalar ledger. Current preharvest roots/canopy also drive same-day scalar ET. Numerical conservation thresholds were not relaxed.

## Evidence

- 51 scalar scenarios: 19,345 simulated days; three management templates, nine choices including custom, planting-date shifts, two-year retention/replacement, cold/warm/dry/wet/zero-N/high-N/zero-radiation and individual trait limits.
- Six annual spatial runs: 2,190 days; all three templates with both Richards and prescribed flow, independent plant and total-N ledgers.
- English/Chinese backend: 245/218 tests passed; frontend: 24/22 tests passed and both production builds succeeded. Tests cover every managed function/model isolation, graph wiring, changed planting dates/species, cut partitions, retained roots, pause/step/rewind, formula preservation, invalid-plan atomicity and archive replay.
- Full input definitions, forcings, trajectories and spatial fields are in [plant_management](plant_management/report.json); machine-readable summary and hashes are in [plants_current_report.json](plants_current_report.json). Earlier development attempts remain locally archived; only the source-matching final batch is release evidence.

MiroFish's actual qwen-plus LLMClient completed functional and physical advisory reviews after one failed physical request. Its six substantive proposed corrections were checked against full expressions and independent ledgers. They misread existing guards/root persistence or treated internal residues as external inputs; those changes were rejected. For example, soil 100 g plus plant 10 g, uptake 2 g, turnover 1 g, harvest export 3 g and harvest residue 1 g leave soil 100 g and plant 7 g: total residual 110−100−7−3=0, plant residual 10+2−1−3−1−7=0. Adding turnover to the total boundary or removing harvest residue from the plant ledger would introduce errors. Its proposed test directions were included; MiroFish did not supply measured ground truth or execute a soil solver.

These are implementation and numerical checks. They do not establish field prediction accuracy or exhaustive correctness for arbitrary edited functions. FAO56 supplies root-depth context; thermal/RUE/tissue-N/turnover assumptions require site and cultivar calibration.

Reproduce from the repository root, with a fresh output directory:

```bash
python validation/validate_plants.py --output-dir validation/plant_reproduction
```

Legacy custom-formula compatibility: a retained `p_sowing_day` remains a planting threshold with its original value, never an alias of the current calendar clock. Other legacy constants still referenced by additional custom outputs are retained as real parameters. A regression checks a custom `day >= p_sowing_day + 10` threshold at days 39/40 and after another calendar edit. The previous public report remains linked from the current summary; its complete evidence is also available in the preceding Git revision.
