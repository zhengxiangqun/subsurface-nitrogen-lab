# Complete case JSON and driver/function effects

Use **Import complete case** to download a runnable 7-day or 365-day synthetic case, JSON Schema and the current case. Select a JSON file for isolated validation, review the preview and explicitly apply. The current complete case is saved as a version before applying.

|Field|Content|
|---|---|
|schema_version|Must be 1|
|dataset_name / revision|Dataset name and model revision|
|definition|Complete model, executable functions, parameters, initial stocks, graph, model outputs and layout|
|definition.input_fields|Driver identifiers, labels, units, defaults and ranges|
|definition.nodes[].outputs.<variable>.expr|Executable output expression|
|definition.parameters / states / commits|Parameter values, initial states and next-day output-to-state mapping|
|definition.plant_management|Species, planting dates, growing periods and harvests|
|forcing|One object per day; consecutive day from 1; q_l_d in L/day and tn_mg_l in mg N/L are required; other units follow input_fields|
|spatial_config|Grid, hydraulic parameters, boundary conditions and reaction expressions|
|trajectory|Optional generated history and revision_definitions; restored circuit days are recomputed and checked|

Templates contain full functions and synthetic example values and can be imported and calculated. JSON excludes comments, trailing commas, NaN and Infinity. Illustrative ellipses in the UI are not runnable content. Kernel validation checks formulas, dependency cycles, parameter ranges, calendars and independent balances. Preview validates spatial configuration; spatial fields are recomputed after import, not calculated for the full horizon in preview.

**Add driver port** now displays existing drivers' actual direct functions, mathematical expressions, descriptions, principles, downstream model outputs and next-day states. Paths are derived from current expression dependencies. Raw TN enters feed_n=q_l_d*tn_mg_l/1000 in the source function and flows into subsequent treatment and soil functions.

A newly declared driver has no effect until a function references it. To connect it immediately, select its actual function/output and edit the expression to reference the exact new identifier. The kernel validates the edited definition and uses it from the current day while preserving completed history. No pH response is invented automatically. Mass or water source changes also require corresponding balance and inventory connections. Existing function editors, curves, pause controls and isolated calculation remain available.
