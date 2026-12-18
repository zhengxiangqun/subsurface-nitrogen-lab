# Subsurface Nitrogen Lab

An English, locally computed research workspace for **nitrogen transport during decentralized domestic wastewater subsurface irrigation**. Python performs the calculations; TypeScript/React Flow renders editable model circuits, connected parameter pins, process curves and a synchronized 2-D soil section.

## Run locally

Tested with Python 3.12 and Node.js 24. In a terminal opened in this repository:

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cd frontend
npm ci
npm run build
cd ..
python start.py
```

Open [the local workspace](http://127.0.0.1:8770/#spatial). Calculations require the running local Python service. VS Code tasks and a Python debugger configuration are included.

## Work with the system

1. Import CSV/XLSX drivers and map columns with explicit units, or start with the labeled synthetic example. Download the input template from the toolbar.
2. Open **Circuit design and simulation**. Each model expands into executable functions. Parameter and forcing pins connect to the actual consuming expressions. Click a model, function or pin to inspect its principle, inputs, outputs and current values. Drag title bars to arrange modules; drag pins to propose a validated expression rewire.
3. Edit formulas, parameters or initial states. The restricted mathematical evaluator rejects arbitrary code, unresolved variables and same-day dependency cycles. Definition edits pause execution. Choose recalculation from the start or the current day; changes to initial physical inventories require a restart.
4. Run continuously, step one function/day, pause, set a breakpoint or rewind a completed day. Every module exposes computed output curves. Each model and function also supports isolated calculation with explicit boundary inputs.
5. Open **2-D soil nitrogen transport**. The effluent and committed simulation clock drive a conservative spatial diagnostic branch. Inspect its internal process circuit, concentration map, daily curves and mass ledger. Spatial water functions, boundary routing, rate laws and grid/transport parameters are editable. Applying them pauses and replays the completed days.
6. Export results, graph netlists and complete cases. New cases include historical model revisions and committed trajectories. Importing them through the UI recomputes and checks the archive before restoring it; partial function steps resume at the current day's boundary. Spatial configuration is included.

### Nitrate inputs, irrigation control and paired diagnostics

Open **Irrigation and nitrogen inputs** (`#management`) for daily TN/NH4-N/NO3-N, full/capped/demand allocation, explicit remaining-effluent accounts, isolated runs and editable connected functions. Existing archives are upgraded only on Apply. The 2-D page compares actual inputs, uptake constraints and distinct control-volume equations on the common completed prefix. See [usage, scientific limitations and synthetic full-year results](docs/nitrate-and-irrigation.md).

### Editable plants, planting dates and harvests

Open **Plants and cultivation calendar** (`#plants`). Select a vegetable/vegetation profile or custom plant, then edit planting dates, terminal harvest, growing duration and repeated cuts through date fields or draggable bars. Rotation, cutting/regrowth and perennial overwinter retention participate in actual growth, annual uptake and physical plant-N inventories. Run drafts independently, apply/recalculate paused, or start at day 1 for step/run. All equations, pins and curves remain editable. See [management, accounting and verification](validation/PLANT_CALENDARS.md). Presets are engineering examples requiring local calibration.

### Traditional mathematical notation

Open **Mathematical formula catalogue** in the toolbar to browse all expressions in the active definition (the three-crop template has 204 executable outputs across 33 function modules; the legacy single-crop definition has 134 across 25), or filter by model. Function details, circuit curves and expression editors also display fractions, subscripts, superscripts, roots, exponents and piecewise conditions. The mathematics is generated from the same validated expression syntax tree used by the calculation engine; editing the executable expression updates its mathematical preview.

Expand **Calculation expression, symbols and units** to see the original code expression, the symbol-to-variable legend, meaning and units, or copy LaTeX. Code expressions remain the editable source. The 2-D process circuit separately shows its structural conservation equations and the actual editable constitutive/rate functions. Explanatory model overview equations are labeled as structural descriptions; custom overview notation can use a `latex:` prefix. KaTeX and its fonts are bundled locally. Formatting does not run a model or change its state.

Notation checks and their scope are recorded in [the notation verification record](validation/notation_checks.json).

## Numerical method and scope

The editable process circuit approximates pretreatment, water balance, soil nitrogen reactions and vegetation uptake using editable equations inspired by ADM1, HYDRUS, DNDC and DSSAT concepts. These are **process approximations**, not the four original coupled solvers. Their binaries and source trees are not distributed here.

Version 0.3 solves **2-D mixed-form Richards flow** with editable van Genuchten retention, Mualem conductivity, boundary-routing expressions and water-extraction stress. Upstream-mobility finite volumes and a damped Newton sparse solve compute water storage and signed lateral/downward Darcy face fluxes. The same accepted face fluxes drive conservative nitrogen advection/dispersion; no bucket drainage or prescribed velocity enters the new flow mode. Water and nitrogen have separate independent mass ledgers. Inspect pressure, water content, both flux components and N concentrations; direction arrows show the final accepted water step (fixed visual length).

Ammonium has fixed linear sorption capacity `theta*(retardation-1)` relative to the declared reference moisture. Concentration uses the evolving water volume. Organic nitrogen is immobile. Editable reaction laws can use local `water_content` and `water_saturation`; drag reaction links to change the actual operator sequence. Spatial constitutive functions support pointwise isolation, and the complete water–nitrogen module supports isolated daily driver rows. Circuit editing, per-module curves, pause/step, data import and archive replay remain available. The conservative grid stencil itself is fixed; validated boundary expressions and reaction links can be edited.

The initially nitrogen-free spatial soil volume is a **separate downstream branch** sharing effluent and committed time with the scalar circuit. Its losses are not added twice. Hydraulic coupling is one-way: nitrogen does not alter water properties, and the spatial solve does not replace scalar crop feedback. Sides are closed; the bottom can be free-draining or closed; rainfall is imposed infiltration without runoff. ET is moisture-limited water removal. No freezing/thawing or field calibration is included. Archived cases without `flow_mode` keep their original prescribed physics until explicitly migrated.

An optional **actual HYDRUS-1D** executable adapter runs fresh, independently generated water-column cases through `/api/native/hydrus/column`. This is the first native-solver integration stage, not HYDRUS-2D. Install the pinned [Phydrus Fortran source](https://github.com/phydrus/source_code/tree/5796198b60002e4245d0d466f6f61bd3fae49c41) separately and set `HYDRUS_EXECUTABLE` (plus `HYDRUS_LIBRARY_DIR` and `HYDRUS_WSL_DISTRIBUTION` for a Linux binary on Windows). Native binaries are not bundled. Missing/failed executions report an error with no replacement output. Fresh input/output artifacts remain under the ignored local `data/native` directory. The built-in GUI benchmark is 3 days of surface infiltration at 10 mm/day, without ET/N; it preserves the shared trajectory.

## Verification and data

The latest plant-calendar campaign passed 51 scenarios (19,345 process days) and six annual spatial runs (2,190 days); the three-crop template has 92 connected parameters. See [current plant evidence](validation/plants_current_report.json). The full-surface campaign continued through 17 December 2026. The historical single-crop scalar checks cover all 25 functions, 134 outputs, 45 parameters and the declared drivers/states, with separate records for calculated cases and correctly rejected configurations. The coupled rerun completed 34 reference climate scenarios of 30 days each. All 11 editable spatial functions, including four water-boundary expressions, have pointwise isolation controls. See [current campaign results and limits](validation/full_surface_checks.json).

The preserved `vg_n=1.05` failure was repaired on 17 December 2026 without changing its legal parameter range or relaxing conservation tolerances. The final low-n rerun completed 12/12 configurations and 360 days; spatial regression passed 89/89, with 34 additional 30-day coupled reference scenarios. See [the numerical repair, original native comparison and retained limitations](validation/LOW_N_FIX.md). Older failed records retain their original source hashes and scope; this does not establish correctness for arbitrary parameter combinations or field predictions.

The v0.3 coupled checks and their numerical scope are in `validation/coupling_v030/`; rerun with `python validation/validate_coupling.py`. Previous 23,760 annual scenarios below belong to the v0.2 scalar/prescribed-flow baseline, **not** the new Richards solver.

```bash
python -m pytest tests -q
cd frontend
npm test
npm run build
```

Tests cover every process with known-input scalar references, annual independent water/N balance checks, formula fault injection, isolated calculations, data mapping, graph wiring, pause/rewind, historical-revision replay, Gaussian diffusion, grid convergence, advective centroids, retardation, reaction decay and spatial mass conservation. See [validation documentation](validation/README.md) for the completed scenario counts, provenance, numerical tolerances and coverage limits.

The China campaign uses 34 modeler-selected climate/soil reference points, literature soil/plant parameters, declared sensitivity assumptions, and official rural wastewater coefficients for 350 administrative units in 31 mainland provincial-level regions. A reference point is not a provincial average. NASA POWER climate and SoilGrids soil values are gridded products, not field samples. Published black/grey quality is available only for some provinces and stream types. Missing observations remain identified as gaps.

MiroFish's configured LLM client supported multi-role review and synthetic stress-case proposals. Deterministic Python solvers performed the physical calculations. MiroFish generated no measured ground truth; its social-media agent simulator was not used as a soil solver.

## References and rights

- [NASA POWER daily API](https://power.larc.nasa.gov/docs/services/api/temporal/daily/)
- [SoilGrids WCS and attribution](https://dev-docs.isric.containers.wur.nl/globaldata/soilgrids/wcs.html) — SoilGrids data: CC BY 4.0.
- [FAO 56 evapotranspiration and crop-root references](https://www.fao.org/4/x0490e/x0490e00.htm)
- [Regional rural wastewater design reference](https://doi.org/10.3390/su10082597)
- [Reported black/grey water quality, Table 1](https://doi.org/10.11833/j.issn.2095-0756.20260114)

Public source release by the repository owner. No additional general source-code license has been assigned. Third-party packages and data retain their respective licenses. No private inputs, credentials or original proprietary solver files are bundled.

## Daily driver entry and import

Use the header import button for online table entry, Excel/CSV templates and file mapping preview. See [entry rules and field units](docs/driver-inputs.md).

## Complete case format and driver paths

[Runnable JSON formats and actual driver/function paths](docs/case-format-and-ports.md).

## Simulation result export

[Export formats, units and immutable capture](docs/results-export.md).

## Local service entry compatibility

[Canonical and retired preview addresses](docs/service-entry.md).

See [bidirectional spatial crop and irrigation feedback](docs/bidirectional-feedback.md) for the editable daily loop and synthetic before/after results.

### Three-chamber septic and greywater routing

Open `#septic` to configure explicit blackwater and greywater inputs, a 2:1:3 equal-depth liquid-volume design, a facultative first chamber and oxygen-free second/third chambers with greywater entering chamber 3. Required inputs are not imputed. [Methods, limitations and verification](docs/septic-three-chamber.md).

Continuous subdaily three-chamber mode repeats the real editable graph, with step-size controls, daily/step scopes, local balances and actual leach-field boundary profiles. See [methods and synthetic convergence](docs/septic-subdaily.md).
