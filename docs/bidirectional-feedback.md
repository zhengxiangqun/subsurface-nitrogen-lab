# Daily bidirectional spatial feedback

Set **Spatial feedback_mode** to **1** on the 2-D page and apply; 0 retains the one-way baseline. Richards and a plant calendar are required. The spatial branch owns crop state, biomass and root-zone irrigation decisions; the scalar circuit remains a reference. Its accepted transpiration limits daily N demand, actual N uptake updates growth, and realized growth modifies next-day roots/canopy through three editable functions. Integrated rooted-cell water storage drives irrigation. Main-circuit crop/calendar functions are reused; edits replay the current definition from the raw committed driver prefix. Functions, pins, curves, pause/step/rewind, reaction rewiring and isolated calculations remain available. Use Load seven raw driver days for feedback isolation, since soil boundary outputs alone do not define upstream wastewater production.

This is daily explicit feedback, not a same-day nonlinear crop/water iteration. Soil and plant initial N must currently be zero; spatial background initialization is a separate task. Root/canopy response functions are declared engineering assumptions requiring calibration. Unapplied effluent remains an unresolved destination, with separate whole-system N and water checks. Scalar soil inventory is excluded from the spatial whole-system ledger.

Four synthetic 365-day paired runs use 40 m², 400 L/d, TN60/NH4-N20/NO3-N10 mg N/L, artificial climate and three crops. Values below are g N/m². No field dataset is included.

| Case | Applied N | Uptake | Harvest N | Leaching N |
|---|---:|---:|---:|---:|
| allocation_0_feedback_0 | 199.0465 | 9.4641 | 5.4570 | 88.0971 |
| allocation_0_feedback_1 | 199.0465 | 8.1320 | 4.6874 | 88.8543 |
| allocation_2_feedback_0 | 36.8019 | 4.4469 | 2.5696 | 2.0138 |
| allocation_2_feedback_1 | 59.2036 | 4.4943 | 2.6003 | 7.7878 |

Columns: case | applied N | uptake | harvest | bottom leaching. With full irrigation, feedback reduces harvest about 14%; with demand irrigation, rooted storage changes allocation, raising applied N from36.80 to59.20 and leaching from2.01 to7.79gN/m². Crop-feedback and controller-volume changes act jointly; this is not a unique causal decomposition. Demand-feedback still diverts about103.25m³ and5.59kgN on the full40m² system; diverted N is not removal. Results, inputs and definitions are in validation/feedback/results.json.gz. Reproduce with python validation/validate_feedback.py. Scientific field validation and tighter exchange-time/grid studies remain outstanding.
