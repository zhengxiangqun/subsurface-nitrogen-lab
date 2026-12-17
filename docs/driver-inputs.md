# Daily driver entry and file import

Open **Import driver data** in the header. **Enter a table** supports editable daily rows, a configurable horizon, adding/copying rows and CSV export. **Import a file** accepts CSV, UTF-8/GB18030 text and XLSX. Both paths use the existing mapping preview and explicit apply step; preview alone does not replace drivers. Choose replacement or append before applying.

The Excel template has 365 blank daily records, numeric validation, units and a separate instructions/data dictionary sheet. Delete unused trailing records for shorter runs. The parser prioritizes **Driver data (import)** even when the instructions sheet was active on save. Use one header row, without unit rows, totals or merged cells. Limits are 3660 records, 100 columns and 5 MB.

|Code|Meaning|Unit|Required/default when unmapped|
|---|---|---|---|
|day|Consecutive simulation day|d|Start at 1, or select automatic numbering|
|q_l_d|Daily raw wastewater volume|L/d|Required; multiply m³/d by 1000|
|tn_mg_l|Raw wastewater total N, as N|mg N/L|Required|
|cod_mg_l|Raw wastewater COD|mg COD/L|400|
|temperature_c|Air/reaction temperature|C|20|
|rain_mm|Daily rainfall|mm/d|0|
|pet_mm|Daily potential evapotranspiration|mm/d|3|
|solar_mj_m2_d|Daily solar radiation|MJ/(m²·d)|15|
|extra_water_l_d|Nitrogen-free additional water|L/d|0|

These are raw inflow drivers; treatment effluent is calculated. The base circuit splits black/grey water using model parameters. Separate measured black/grey water streams need declared drivers connected to the appropriate functions.

Zero is valid. A blank mapped value is rejected, never silently converted to zero. To explicitly use an optional default, check its default in table entry or leave that field unmapped in file preview. Constant 20 C does not represent annual weather. Use daily observations or documented scenario assumptions for seasonal studies. Unit conversion is explicit: original value × scale + offset. Only the declared unit is auto-recognized in unit-bearing headers.

Set the actual date of simulation day 1 in the cultivation calendar. Import does not change planting dates. Soil parameters, initial stocks, species and harvest schedules remain in their model panels. Custom drivers must be declared and connected first; the online table and CSV template follow active fields, while Excel contains the nine base fields. The 7-day example is synthetic, not observed regional data.

Imported values use the existing calculation kernel, wiring, curves, pause controls and isolated module execution.
