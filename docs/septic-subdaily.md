# Continuous subdaily three-chamber integration

The actual editable graph repeats within each supplied day. Blackwater enters chamber 1, greywater enters chamber 3, and only chamber 3 effluent reaches the leach field. Volumes use the explicit equal-depth design ratio 2:1:3. This is a process approximation, not full ADM1 or field-calibrated treatment performance.

For each step, the same source, settling, reaction and exchange expressions used by the circuit and isolation API execute with dt=1/N day. Inlet masses and oxygen budgets scale with dt. First-order reactions use 1-exp(-k fT dt); settling uses 1-(1-f_daily)^dt. Mixed outflow uses M_end=A/(1+Q dt/V) and M_out=Q dt M_end/V. Transfer outputs sum over a day; state/instantaneous outputs retain their final substep value. Independent N/COD/water checks guard each step and daily commits. The independent whole-system COD ledger covers represented consumption, diversion and inventories, not unrepresented soil COD transport.

The panel defaults to 48 steps/day (30 minutes), supports 1–288, and explicitly upgrades generated v2 graphs. Custom daily formulas must undergo rate/time-unit review. Existing cases are never silently migrated. Function editing, graphical rewiring, per-function time-domain/aggregation controls, curves, pause, stepping, breakpoints and isolation use the same compiled graph.

Daily flow-weighted effluent TN is total daily outlet N divided by total daily outlet water. It can differ from end-of-day mixed-pool/instantaneous outlet TN during transients. Actual field TN uses allocated mass and water, including N-free dilution. No application means undefined concentration, not measured zero.

Daily summaries use committed daily values. Function pins show actual substeps. Subdaily result exports retain only the current/latest evaluated day; daily cases retain complete reproducible history. The annual campaign additionally stores profiles for days 1, 30, 180 and 365. Soil, crop and irrigation control remain DAILY interfaces: tank refinement does not establish whole-system subdaily convergence.

## Synthetic numerical evidence

Run `python scripts/septic_subdaily_campaign.py OUTPUT_DIRECTORY`. No external field files are read. Archived results are in `validation/septic_subdaily/20261218`. Full regression also checks a passive three-CSTR solution against an independent matrix exponential, decreasing errors for 4–64 steps/day, custom substep wiring, conservation failures, isolation, trajectory replay, independent 2-D feedback, dilution, diversion and no-flow boundaries.

One artificial 365-day seasonal/rotation scenario was run at 12, 24, 48, 96, 192 and 288 steps/day and compared with the archived daily v2 scheme. The criterion was <1% change in selected annual outputs at the finest adjacent pair. At 192→288 steps/day, outlet N changed 0.003916%, outlet COD 0.015977%, and pretreatment gaseous N 0.064540%. These checks support numerical convergence in this scenario, not universal accuracy. High turnover, small tanks or faster edited kinetics require new refinement.

At 288 steps/day, 109500 L, 5110 g N and 32850 g COD enter annually. Liquid tank N=83.8258 g, sludge N=218.9577 g, tank gaseous N=87.9709 g and outlet N=4719.2456 g. Liquid tank COD=406.0311 g, represented tank COD consumption=6966.6873 g and outlet COD=25477.2816 g. With no dilution/diversion, those outlet masses and 109500 L enter the field. Full-system annual water/N/COD residuals are approximately 1.64e-11 L, 1.41e-10 g N and -7.28e-12 g COD. Original conservation thresholds are retained.

The v2 and refined results differ because daily source/reaction/exchange splitting biases process allocation. This is not evidence of changed measured treatment efficiency. The outputs use synthetic rate constants and require tracer residence-time data, separate stream flows/speciation/COD, liquid temperatures, DO/ORP, active volumes, sludge and downstream observations for scientific validation.

Final independent compatibility run: an 8x8 bidirectional Richards water/N section completed all 365 days with 48 tank substeps/day. Maximum daily whole-system residuals were 3.69657e-10 m³ water and 7.33813e-12 g N. This checks daily interface compatibility, not hourly soil forcing or soil COD transport.
