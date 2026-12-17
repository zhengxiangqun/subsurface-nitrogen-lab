# Low-n Richards convergence repair — 17 December 2026

The preserved `vg_n=1.05` failure now completes the specified verification scenarios. The public parameter range remains **[1.05,5]**. No mass-balance or nonlinear residual acceptance tolerance was relaxed.

## Repair

State-dependent harmonic face conductivity could produce nonmonotone flux derivatives at a sharp wetting front. Faces now use upstream mobility selected by total hydraulic potential, with matching flux Jacobians. The spatial stencil remains conservative: each interior face contributes equal and opposite water fluxes, and those exact accepted fluxes transport nitrogen. This is a **first-order spatial scheme**, with numerical diffusion that must be checked by refinement. Method reference: [Bassetto et al., ESAIM M2AN (2021)](https://doi.org/10.1051/m2an/2021047).

The default van Genuchten–Mualem conductivity is evaluated in an algebraically equivalent form using `log1p`/`expm1`; subtracting rounded near-saturated water contents no longer destroys its effective saturation. Default pressure derivatives are analytic. Edited functions remain evaluated from their actual restricted syntax trees.

For the default constitutive pair with 1<n<2, a failed pressure Newton attempt retries the same residual in the variable u=−|h|^(n−1) for h<0, u=h otherwise. The returned pressure, storage and fluxes must satisfy the original cell residual <2e−11, step water balance <2e−8 m³, daily water balance <2e−7 m³ and the unchanged nitrogen checks. Trial states are not committed. The old pressure search bound |h|<10⁶ prevented valid low-n dry states: inverse retention at θ=0.15 already requires a more negative head. The transformed solve computes these heads without clipping, subject to a finite-arithmetic guard.

## Final evidence

| Check | Result |
|---|---:|
| Low-n configurations | 12/12; 360 days |
| General spatial function/parameter scenarios | 89/89; 263 days |
| Reference climate coupled scenarios | 34/34; 1,020 days |
| English / Chinese backend tests | 219 / 192 passed |
| English / Chinese frontend tests | 17 / 15 passed; both builds passed |
| Maximum independently recomputed low-n daily water residual | 1.33903e-10 m³ |
| Maximum independently recomputed low-n daily N residual | 1.00302e-14 g N |

The low-n design includes 8×8, 16×16 and 40×24 grids, closed/free-drainage bottoms, maximum steps of 0.05/0.1/0.2 day, constant input and wet/dry rainfall pulses. Daily pressure, moisture, signed face fluxes, nitrogen fields, inputs and independent ledgers are archived in [low_n_fix](low_n_fix/summary.json). The 80-digit Decimal conductivity reference covers h from −10⁻¹⁶ through −10²⁰ m. Jacobian sign, finiteness, finite-difference consistency, exact equilibrium and constant-concentration transport are checked. Live Chinese/English isolated results matched exactly; both existing 365-day cases, edited definitions, layouts, history and paused states were preserved.

## Actual native comparison

A fresh original HYDRUS-1D executable ran five days of 10 mm/day infiltration, without ET or N. Final native nodal fields are now retained. Across 20/40/80 layers, pressure-profile RMS errors were 0.0323738, 0.01749601, 0.008171678 m; moisture-profile RMS errors also decreased on each refinement. This is a whole-field check against a finite native discretization, not field calibration or native 2-D nitrogen verification.

The prior single extrapolated surface-point error **was not monotone**, and its failed report remains retained locally. That diagnostic is still explicitly reported as `legacy_surface_point_error_monotone=false`. Refinement acceptance now requires decreasing **both whole-profile RMS errors** and finest pressure RMS <0.01 m, while retaining the original finest surface-head <0.01 m and all storage/drainage <2e−4 m bounds. No conservation threshold changed. See [the current native/coupling report](coupling_current_report.json).

MiroFish's configured LLM client completed two advisory reviews. Several proposed derivative/chain-rule and `expm1` changes were mathematically incorrect and were rejected after code and numerical checks; its proposed tolerance relaxation was also rejected. Its suggestions are not physical reference results, and its social-media simulator was not used.

## Reproduce and limits

```bash
python -m pytest tests -q
python validation/validate_low_n.py --output-dir validation/low_n_runs/new_run
python validation/validate_coupling.py --days 30 --sites 34 --output-dir validation/coupling_runs/new_run
```

Use a fresh output directory for each run. Start-time source hashes and every final-case artifact are retained. Earlier failed, interrupted and source-mismatch development rounds remain in the local project archive; they are not counted as independent final scenarios. Current scalar formula sweeps are retained from the prior release because those scalar kernels did not change; this repair reran the backend/UI regressions and spatial/coupled scenarios. Arbitrary user expressions and all possible parameter combinations still require their own checks. Local hydraulic/plant parameters have not been calibrated against field observations.
