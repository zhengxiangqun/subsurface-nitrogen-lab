# Nitrate, irrigation allocation and model comparison

Open **Irrigation and nitrogen inputs** (`#management`). Existing archives keep their original equations until **Apply** is selected. Applying archives the old case, adds ordinary connected function nodes, and pauses at day 1 or recalculates the full record. To retain old hydraulic behavior, deselect **Root depth limits available water**. Edited functions are retained when settings or planting calendars are reapplied.

Choose historical fractions or daily **TN, NH4-N and NO3-N**, all concentrations as N. Measured mode requires explicit ammonium and nitrate values (including intentional zeros); their sum must not exceed TN. The remainder is organic-equivalent N. Edit daily rows, explicitly bulk-fill a constant synthetic scenario, or use the driver importer. After applying, CSV/XLSX templates include both species. Missing speciation is not a measured zero.

Nitrate passes conservatively through the simplified pretreatment. It is allocated with water and reaches both the single-layer nitrate pool and the prescribed/Richards spatial source. Nitrate reactions/storage inside the three tanks are not represented.

Allocation modes are full application, daily cap, and demand. Demand uses the previous **single-layer** soil water inventory, target water content and layer depth, credited same-day rain, potential ET and an optional active-growth gate. It does not read local 2-D pressure heads. Actual mixed organic N, ammonium, nitrate and COD share the allocated-water fraction. Unapplied water and N leave through an explicit **unresolved other destination** ledger; no storage, treatment or later reuse is assumed. Reducing soil leaching by diverting effluent is not whole-system nitrogen removal.

The new demand and allocation nodes expose real input/output pins, editable expressions, principles, isolated execution and daily curves. Existing graph rewiring, mathematical notation, run/pause/step/rewind, plant calendars and result exports remain available. Export summaries include applied nitrate, demand, allocation fraction, diverted water/N and their cumulative accounts. The physical scene uses actual allocated flow and a separate diverted-N fate.

## Why the single layer and 2-D differ

The **2-D soil nitrogen transport** page contains a read-only, same-day comparison normalized by actual surface area. The two models are separate downstream control volumes, not two views of identical equations. The comparison reads only accepted spatial cache days; it does not advance either clock.

| Factor | Single layer | 2-D default |
|---|---|---|
| Hydrology | Daily completely mixed finite reservoir; ET then gravity drainage | Substepped Richards flow, localized source, local water extraction and signed Darcy transport |
| Depth | 1 m by default | 2.4 m by default; a deeper outlet changes travel time and residence |
| Uptake | Minimum of demand, daily accessible fraction times root-depth fraction and mineral stock | Local mineral stock times root mask and first-order rate (0.01/d by default), with shared demand only as a ceiling |
| Reactions | Moisture/oxygen/carbon-limited mineralization, nitrification, denitrification and NH3 | Independently editable temperature-rate laws; no carbon inventory limiter in default denitrification |
| Gas | NH3 + nitrification N2O + denitrification | Denitrification only |
| Order | Daily reactions, uptake, mixed flushing | Each accepted water step, transport, selected reaction order |

The new root-water option limits **available water** by root depth instead of reducing potential transpiration merely because roots are shallow in wet soil. Its synthetic isolation test gives 4 mm/d actual transpiration with sufficient accessible supply versus 0.4 mm/d in the retained historical mode. COD half-saturation is scaled by area relative to the case's explicit reference area. Identically scaled land area, flows, tank volumes and physical inventories now retain unit-area results. Scaling area while leaving tank volume fixed changes hydraulic residence time and is not an equivalence test.

## Synthetic verification

Run `python validation/validate_management.py`. Inputs are entirely synthetic: 40 m², 400 L/d, TN 60, NH4-N 20 and NO3-N 10 mg N/L, an explicit sinusoidal temperature cycle, artificial rain and the example crop rotation. Four full-year paired cases include a depth-only intervention; all input rows, definitions and accepted daily outputs are saved in `validation/management/` with SHA256 hashes.

Values below are single layer / 2-D, g N/m² over 365 days:

| Case | Applied N | Uptake (internal transfer) | Harvest export | Bottom leaching |
|---|---:|---:|---:|---:|
| mode_0_default_2d | 199.047 / 199.047 | 64.129 / 9.464 | 36.752 / 5.457 | 59.095 / 88.097 |
| mode_0_matched_depth | 199.047 / 199.047 | 64.129 / 9.404 | 36.752 / 5.422 | 59.095 / 138.705 |
| mode_1_default_2d | 99.523 / 99.523 | 51.070 / 7.396 | 29.273 / 4.274 | 16.794 / 23.898 |
| mode_2_default_2d | 36.802 / 36.802 | 31.863 / 4.447 | 18.283 / 2.570 | 0.385 / 2.014 |

The depth-only intervention scarcely changes uptake but substantially changes bottom export. Thus matching depth alone does not reconcile uptake: rate/access rules, local exposure, hydrology and order remain distinct. This paired intervention does not uniquely apportion all interacting causes or establish which model is correct.

A separate closed, source-free, fully rooted nitrate pulse matches `M(t)=M0 exp(-kt)` over 30 days at 0.01/d and `-ln(1-0.23)`/d to floating-point precision. This shows that a daily 23% extraction and a 0.01/d kinetic law are different assumptions even before transport. It is not a fitted plant parameter or a recommendation to increase uptake rates.

The maximum daily process N residual in the four annual cases is below 6e-13 g N; the maximum spatial N residual is below 9e-14 g N and water residual below 1e-10 m³. No solver bounds or conservation thresholds were relaxed. Full regression includes vg_n=1.05, old trajectory restore, model/function isolation, edited expressions, pause/seek, all modes, rain/growth gating, species rejection and dynamic XLSX fields. Two new API/notation regressions additionally check read-only comparison and management formula rendering.

These checks verify arithmetic, accounting and software behavior. They do not constitute field calibration, a native 2-D solver equivalence study, independent validation of crop demand, or a fully bidirectional spatial water/N–plant feedback model. Original solver integration and local water/N/gas/plant measurements remain separate tasks.
