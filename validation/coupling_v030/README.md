# v0.3 coupled-water verification

`report.json` records 34 declared scenarios using the first 30 days of each 2023 climate point, an 8×12 grid, three reference soil classes and rotated reference plant settings. This is a numerical robustness check, not nationwide field calibration or the full combination campaign. The earlier failed batch is retained in `initial_diagnostic.json` and is not release acceptance.

The five-day original HYDRUS-1D comparison uses surface infiltration without ET/N and identical default van Genuchten–Mualem parameters. `native/` contains the fresh three input files and the actual T_LEVEL.OUT used for the report; hashes refer to those bytes. Vertical refinements 20/40/80 compare depth-integrated water storage, cumulative drainage and extrapolated surface pressure. Surface-head error remains about 6.3 mm on the finest grid; there is no claim of full profile/2-D/native nitrogen validation. Original source/binaries are not included.

`backend-tests.xml` records the 122 passing English backend checks, including analytic hydrostatic/Darcy tests, variable-storage free-stream preservation, real lateral wetting, local moisture rate edits, independent ledgers, rollback, responsive pause during replay and isolation. UI steps are documented separately in the workspace delivery record.
