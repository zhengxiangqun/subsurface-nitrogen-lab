# Verification record

Latest plant/calendar extension: [management and ledger scope](PLANT_CALENDARS.md), [current counts](plants_current_report.json), [51 full scenario records](plant_management/report.json). English/Chinese backend 245/218 and frontend 24/22 passed. Historical counts and missing-physics statements below apply to the explicitly dated v0.2 baseline.

Current Richards repair: see [17 December 2026 low-n verification](LOW_N_FIX.md), [machine-readable results](low_n_fix_report.json) and [current coupling/native report](coupling_current_report.json). The dated annual campaigns below remain the historical v0.2 scalar/prescribed-flow baseline.

Execution date: **2026-12-15, Asia/Shanghai**. These are implementation and numerical experiments, not site-calibrated predictions.

## Completed annual scenarios

| Batch | Completed / passed | Simulated days | Design |
|---|---:|---:|---|
| National reference + soil-active-N sensitivity | 16,524 / 16,524 | 6,031,260 | 34 selected grid points × 3 hydraulic reference classes × 6 plant parameterizations × 3 hydraulic loadings × 3 TN design values × 3 active-soil-N fractions |
| Official rural wastewater coefficients | 6,300 / 6,300 | 2,299,500 | 350 administrative coefficient units × 3 hydraulic classes × 6 plant parameterizations; each uses its province's selected climate/soil reference point |
| Paired black/grey literature scenarios | 324 / 324 | 118,260 | JX and HB paired stream quality × 3 hydraulic classes × 6 plants × 3 loadings × 3 assumed blackwater flow shares |
| English 2-D spatial branch | 612 / 612 | 223,380 | 34 reference climates × 3 hydraulic classes × 6 plant parameterizations; 20 L/m²/d, 30 mg N/L |
| **Total** | **23,760 / 23,760** | **8,672,400** | 25 process functions per day: **216,810,000 actual process-function executions**; spatial calculations add their own CFL substeps |

Each scenario runs 365 days. Repeated diagnostic/development batches are excluded from these totals. The spatial branch shares actual process effluent and committed days, while retaining a separate initially N-free soil control volume. See the machine-readable summaries and compressed per-case results in [results](results/).

The national sensitivity batch's maximum independently recomputed daily N residual was about **5.18e-13 g N**, with zero daily water residual. The final 2-D batch completed **959,227 CFL substeps**, with a maximum daily N residual about **9.24e-14 g N**. These values describe numerical conservation, not prediction error against measurements.

## What was checked

| Function or property | Evidence |
|---|---|
| All 25 scalar process modules | Known-input numerical references in `tests/test_process_references.py`; every module is covered |
| Real parameter/output wiring | Backend dependency graph, 45 connected model parameters, frontend graph-pin tests; edits regenerate dependencies |
| Formula evaluation and graph edits | Unknown-variable/cycle rejection, supported-math restrictions, fault injection, real downstream-output changes |
| CSV/XLSX import and unit mapping | API and file-parser tests; explicit missing-data handling and concentration/flow conversion checks |
| Run, pause, one-node/day steps, breakpoints and rewind | Engine/API tests and local browser acceptance |
| Model/function isolation | Same compiled functions with explicit independent inputs; isolation leaves the main run intact |
| Historical hot edits and saved cases | Archived model revisions are replayed day by day; altered archives are rejected before replacing live state |
| Spatial source, transport, reactions and sinks | Exact first-order decay, Gaussian diffusion, grid refinement, advective-centroid/retardation and bottom-export tests |
| Combined spatial calculation | Source + transport + reaction + uptake refinement tests and 612 actual annual scenarios |
| Editable spatial internal circuit | Reaction-pin reconnection changes the actual operator sequence and replays history; rate-input labels follow validated AST dependencies |
| Dynamic maps, internal curves and explanation panels | Browser acceptance: step/run/pause/rewind, function editing, explanation inspection and isolated saturated-conductivity result |
| Translation | Chinese/English kernels: 365 days × all 134 scalar outputs, maximum numerical difference **0** |
| Derived ET0 | Independent PyEt FAO56 implementation: 12,410 point-days; maximum difference below **4.57e-10 mm/d**; final driver CSVs also checked |

Detailed automated test counts and source hashes are recorded in `release_checks.json`. Test/line coverage does not imply every possible input, branch or physical process has been validated. The independent GPT reviewer route was **same-family / provisional**; MiroFish advice was separately triaged against code and numerical evidence.

## Provenance and limitations

- **Climate:** NASA POWER daily grid data for 2023 at 34 modeler-selected reference coordinates. These are neither province averages nor measured rural weather stations. Reference ET0 uses FAO56 Penman–Monteith with daily mean RH; it is not observed ET.
- **Soil:** SoilGrids mean predictions at three depths in EPSG:3857 windows. The nominal 4 km is a projected width; approximate ground width is `4000*cos(latitude)` m. Co-located positive-pixel masks are used for each depth. N stock is computed from pixel-level TN × bulk density, then integrated by layer thickness. Low valid-pixel coverage is explicitly reported; 24 of the 34 reference windows have at least one layer below 50% common valid coverage. This limits spatial representativeness.
- **Hydraulics:** Three Carsel–Parrish reference classes, not locally measured provincial hydraulic profiles. FC/WP are derived at declared suction heads. The process model is a single-layer bucket; the spatial branch uses prescribed velocity and water content.
- **Wastewater:** The [MEE living-source coefficient handbook, Table 2-1](https://www.mee.gov.cn/uplodfile/%E9%99%843%E7%94%9F%E6%B4%BB%E6%BA%90-%E9%99%84%E8%A1%A8%20%E7%94%9F%E6%B4%BB%E6%BA%90%E4%BA%A7%E6%8E%92%E6%B1%A1%E7%B3%BB%E6%95%B0%E6%89%8B%E5%86%8C.pdf) supplies mixed-rural generation coefficients for 350 prefecture/county or aggregated administrative units in 31 mainland provincial-level regions. Derived concentration is `1000 * pollutant_g_per_person_day / water_L_per_person_day`. It is not separated blackwater/greywater measurement.
- **Separated streams:** Eight province-stream quality records were transcribed from the [2026 review, Table 1](https://doi.org/10.11833/j.issn.2095-0756.20260114). Six provinces have some reported stream values; only Jiangxi and Hubei have both stream types in that table. Original individual samples were not obtained. Unpaired streams and other provinces are not filled with invented observations. Flow-share and unmeasured N-speciation assumptions are retained in the paired experiments.
- **Plants:** Six FAO-root reference groups; RUE, tissue N fraction, degree days and planting rules are generic editable assumptions. Local cultivars/ornamental species have not been calibrated.
- **Missing physics:** Full spatial Richards flow, freezing/thawing, snow, pathogen/salinity safety and detailed species physiology are not included. Mass conservation cannot validate these omitted processes.

NASA/SoilGrids inputs, official coefficients, reported stream values, explicit reference assumptions and numerical outputs are identified separately in [data](data/) and `campaign/data/`. SoilGrids attribution is retained; data are CC BY 4.0. No original proprietary solver sources or private user inputs are included.

## Reproduce

From the repository root:

```bash
python -m pip install -r validation/requirements.txt
python -m pytest tests -q
python validation/campaign/run_campaign.py --limit 1 --name smoke
# Full national sensitivity (use a fresh run name):
python validation/campaign/run_campaign.py --workers 6 --name national_reproduction --soil-background
python validation/campaign/run_official.py official_reproduction
python validation/campaign/run_spatial_campaign.py --workers 6 --name spatial_reproduction
```

The packaged processed climate CSVs reproduce the drivers without an API call. `climate.py`, `soil.py` and `official_wastewater.py` retrieve raw data from the cited official services when required. `validate_climate.py` needs the raw climate responses; download them first with `climate.py`. Availability of an external service is separate from solver correctness.

`sha256.json` binds the public validation assets. Original start-time manifests and detailed review traces remain in the local project audit directory; supplemental post-run provenance is explicitly labeled as post-run. API data and public statistical coefficients remain inputs, not measured output ground truth.
