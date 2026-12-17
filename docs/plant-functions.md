# Plant calendar and inventory: executable functions

2026-12-17

Generated from the executable definition. Planting dates, cuts and traits form actual pins. Species profiles are editable engineering examples.

## Plant calendar clock

Maps the shared clock into a fixed 365-day cycle or absolute simulation day. Leap years require absolute-date events.

Function: fixed-day periodic calendar

Actual inputs: day, p_crop_cycle_days

- `plant_calendar_day` (Calendar day, d): `day-p_crop_cycle_days*floor((day-1)/max(1,p_crop_cycle_days)) if p_crop_cycle_days>0 else day`

## Lettuce (leafy example) · event sequence

Date parameters generate actual sowing, growth, cutting and termination signals. Perennials retain standing inventory outside the active season.

Function: calendar events

Actual inputs: p_plan_spring_end_day, p_plan_spring_start_day, plant_calendar_day

- `period_1` (Active period, 1): `1 if p_plan_spring_start_day<=plant_calendar_day<=p_plan_spring_end_day else 0`
- `start_1` (Planting/onset event, 1): `1 if plant_calendar_day==p_plan_spring_start_day else 0`
- `end_1` (End event, 1): `1 if plant_calendar_day==p_plan_spring_end_day else 0`
- `cut_1` (Shoot cutting fraction, 1): `0`
- `cut_export_1` (Cut export fraction, 1): `0`

## Tomato (fruiting example) · event sequence

Date parameters generate actual sowing, growth, cutting and termination signals. Perennials retain standing inventory outside the active season.

Function: calendar events

Actual inputs: p_plan_summer_end_day, p_plan_summer_start_day, plant_calendar_day

- `period_2` (Active period, 1): `1 if p_plan_summer_start_day<=plant_calendar_day<=p_plan_summer_end_day else 0`
- `start_2` (Planting/onset event, 1): `1 if plant_calendar_day==p_plan_summer_start_day else 0`
- `end_2` (End event, 1): `1 if plant_calendar_day==p_plan_summer_end_day else 0`
- `cut_2` (Shoot cutting fraction, 1): `0`
- `cut_export_2` (Cut export fraction, 1): `0`

## Bok choy (leafy example) · event sequence

Date parameters generate actual sowing, growth, cutting and termination signals. Perennials retain standing inventory outside the active season.

Function: calendar events

Actual inputs: p_plan_autumn_end_day, p_plan_autumn_start_day, plant_calendar_day

- `period_3` (Active period, 1): `1 if p_plan_autumn_start_day<=plant_calendar_day<=p_plan_autumn_end_day else 0`
- `start_3` (Planting/onset event, 1): `1 if plant_calendar_day==p_plan_autumn_start_day else 0`
- `end_3` (End event, 1): `1 if plant_calendar_day==p_plan_autumn_end_day else 0`
- `cut_3` (Shoot cutting fraction, 1): `0`
- `cut_export_3` (Cut export fraction, 1): `0`

## Planting, cutting and dormancy

Periods share one plot and cannot overlap. Dormant perennials retain inventory. Replacement returns all previous plant N to soil.

Function: calendar selection / state transition

Actual inputs: cut_1, cut_2, cut_3, cut_export_1, cut_export_2, cut_export_3, end_1, end_2, end_3, period_1, period_2, period_3, st_plant_slot, start_1, start_2, start_3

- `calendar_slot` (Active calendar period, 1): `1 if period_1>0 else 2 if period_2>0 else 3 if period_3>0 else 0`
- `plant_slot` (Standing plant period, 1): `calendar_slot if calendar_slot>0 else st_plant_slot if (0) else 0`
- `plant_kind` (Plant growth type, 1): `0 if plant_slot==1 else 0 if plant_slot==2 else 0 if plant_slot==3 else 0`
- `plant_new` (New planting, 1): `1 if calendar_slot>0 and (st_plant_slot!=calendar_slot or (plant_kind<2 and (start_1 + start_2 + start_3)>0)) else 0`
- `plant_season_start` (Season onset, 1): `start_1 if plant_slot==1 else start_2 if plant_slot==2 else start_3 if plant_slot==3 else 0`
- `plant_terminal` (Terminal harvest, 1): `end_1 if plant_slot==1 else end_2 if plant_slot==2 else end_3 if plant_slot==3 else 0`
- `plant_cut` (Shoot cut fraction, 1): `cut_1 if plant_slot==1 else cut_2 if plant_slot==2 else cut_3 if plant_slot==3 else 0`
- `plant_cut_export` (Cut export fraction, 1): `cut_export_1 if plant_slot==1 else cut_export_2 if plant_slot==2 else cut_export_3 if plant_slot==3 else 0`

## Plant selection and traits

The standing-plant index selects real root, canopy, thermal, N and turnover traits. Presets are uncalibrated engineering examples; parameters and functions remain editable.

Function: profile selection

Actual inputs: p_plan_autumn_export_fraction, p_plan_autumn_gdd_maturity, p_plan_autumn_litter_rate, p_plan_autumn_max_canopy, p_plan_autumn_min_canopy, p_plan_autumn_opt_temp, p_plan_autumn_plant_n_frac, p_plan_autumn_root_access_coeff, p_plan_autumn_root_initial, p_plan_autumn_root_max, p_plan_autumn_root_rate, p_plan_autumn_rue, p_plan_autumn_seed_biomass, p_plan_autumn_seed_n, p_plan_autumn_senescence_rate, p_plan_autumn_shoot_fraction, p_plan_autumn_tbase, p_plan_spring_export_fraction, p_plan_spring_gdd_maturity, p_plan_spring_litter_rate, p_plan_spring_max_canopy, p_plan_spring_min_canopy, p_plan_spring_opt_temp, p_plan_spring_plant_n_frac, p_plan_spring_root_access_coeff, p_plan_spring_root_initial, p_plan_spring_root_max, p_plan_spring_root_rate, p_plan_spring_rue, p_plan_spring_seed_biomass, p_plan_spring_seed_n, p_plan_spring_senescence_rate, p_plan_spring_shoot_fraction, p_plan_spring_tbase, p_plan_summer_export_fraction, p_plan_summer_gdd_maturity, p_plan_summer_litter_rate, p_plan_summer_max_canopy, p_plan_summer_min_canopy, p_plan_summer_opt_temp, p_plan_summer_plant_n_frac, p_plan_summer_root_access_coeff, p_plan_summer_root_initial, p_plan_summer_root_max, p_plan_summer_root_rate, p_plan_summer_rue, p_plan_summer_seed_biomass, p_plan_summer_seed_n, p_plan_summer_senescence_rate, p_plan_summer_shoot_fraction, p_plan_summer_tbase, plant_slot

- `crop_tbase` (Base temperature, ℃): `p_plan_spring_tbase if plant_slot==1 else p_plan_summer_tbase if plant_slot==2 else p_plan_autumn_tbase if plant_slot==3 else 5`
- `crop_gdd_maturity` (Maturity/regrowth thermal time, ℃·d): `p_plan_spring_gdd_maturity if plant_slot==1 else p_plan_summer_gdd_maturity if plant_slot==2 else p_plan_autumn_gdd_maturity if plant_slot==3 else 650`
- `crop_root_initial` (Initial root depth, m): `p_plan_spring_root_initial if plant_slot==1 else p_plan_summer_root_initial if plant_slot==2 else p_plan_autumn_root_initial if plant_slot==3 else 0.08`
- `crop_root_rate` (Root extension per thermal time, m/(℃·d)): `p_plan_spring_root_rate if plant_slot==1 else p_plan_summer_root_rate if plant_slot==2 else p_plan_autumn_root_rate if plant_slot==3 else 0.0004`
- `crop_root_max` (Maximum root depth, m): `p_plan_spring_root_max if plant_slot==1 else p_plan_summer_root_max if plant_slot==2 else p_plan_autumn_root_max if plant_slot==3 else 0.45`
- `crop_min_canopy` (Initial/regrowth canopy, 1): `p_plan_spring_min_canopy if plant_slot==1 else p_plan_summer_min_canopy if plant_slot==2 else p_plan_autumn_min_canopy if plant_slot==3 else 0.04`
- `crop_max_canopy` (Maximum canopy, 1): `p_plan_spring_max_canopy if plant_slot==1 else p_plan_summer_max_canopy if plant_slot==2 else p_plan_autumn_max_canopy if plant_slot==3 else 0.95`
- `crop_rue` (Radiation use efficiency, g DM/MJ): `p_plan_spring_rue if plant_slot==1 else p_plan_summer_rue if plant_slot==2 else p_plan_autumn_rue if plant_slot==3 else 1.5`
- `crop_plant_n_frac` (New dry-matter N fraction, g N/g DM): `p_plan_spring_plant_n_frac if plant_slot==1 else p_plan_summer_plant_n_frac if plant_slot==2 else p_plan_autumn_plant_n_frac if plant_slot==3 else 0.03`
- `crop_root_access_coeff` (Daily accessible root-zone N fraction, 1): `p_plan_spring_root_access_coeff if plant_slot==1 else p_plan_summer_root_access_coeff if plant_slot==2 else p_plan_autumn_root_access_coeff if plant_slot==3 else 0.23`
- `crop_opt_temp` (Temperature response plateau, ℃): `p_plan_spring_opt_temp if plant_slot==1 else p_plan_summer_opt_temp if plant_slot==2 else p_plan_autumn_opt_temp if plant_slot==3 else 20`
- `crop_shoot_fraction` (Shoot fraction of standing inventory, 1): `p_plan_spring_shoot_fraction if plant_slot==1 else p_plan_summer_shoot_fraction if plant_slot==2 else p_plan_autumn_shoot_fraction if plant_slot==3 else 0.75`
- `crop_litter_rate` (Plant turnover rate, 1/d): `p_plan_spring_litter_rate if plant_slot==1 else p_plan_summer_litter_rate if plant_slot==2 else p_plan_autumn_litter_rate if plant_slot==3 else 0.001`
- `crop_senescence_rate` (Dormant/mature canopy decline, 1/d): `p_plan_spring_senescence_rate if plant_slot==1 else p_plan_summer_senescence_rate if plant_slot==2 else p_plan_autumn_senescence_rate if plant_slot==3 else 0.04`
- `crop_seed_biomass` (seed_biomass, g DM/m²): `p_plan_spring_seed_biomass if plant_slot==1 else p_plan_summer_seed_biomass if plant_slot==2 else p_plan_autumn_seed_biomass if plant_slot==3 else 0`
- `crop_seed_n` (seed_n, g N/m²): `p_plan_spring_seed_n if plant_slot==1 else p_plan_summer_seed_n if plant_slot==2 else p_plan_autumn_seed_n if plant_slot==3 else 0`
- `crop_export_fraction` (export_fraction, 1): `p_plan_spring_export_fraction if plant_slot==1 else p_plan_summer_export_fraction if plant_slot==2 else p_plan_autumn_export_fraction if plant_slot==3 else 0`

## Plant age, thermal time and phenology

Planting/season onset resets thermal time; regrowth cuts reset it at commit. Annuals stop new growth at maturity. Regrowth/perennial types do not permanently stop at the first maturity threshold.

Function: thermal time / temperature response

Actual inputs: calendar_slot, crop_gdd_maturity, crop_opt_temp, crop_tbase, plant_kind, plant_new, plant_season_start, plant_slot, st_gdd, st_plant_age, temperature_c

- `plant_age` (Days after planting, d): `1 if plant_new>0 else st_plant_age+1 if plant_slot>0 else 0`
- `degree_days` (Daily thermal time, ℃·d): `max(0,temperature_c-crop_tbase) if calendar_slot>0 else 0`
- `gdd_new` (Accumulated thermal time, ℃·d): `(0 if plant_new>0 or plant_season_start>0 else st_gdd)+degree_days`
- `growth_phase` (Development fraction, 1): `clamp(gdd_new/crop_gdd_maturity,0,1)`
- `temperature_activity` (Temperature growth multiplier, 1): `clamp((temperature_c-crop_tbase)/(crop_opt_temp-crop_tbase),0,1)`
- `season_activity` (Growth switch, 1): `1 if calendar_slot>0 and (plant_kind>0 or gdd_new<crop_gdd_maturity) else 0`
- `plant_dormant` (Dormancy flag, 1): `1 if plant_slot>0 and (calendar_slot==0 or temperature_activity<=0) else 0`

## Transplant, replacement and turnover

Transplant N is an explicit external input. Replacement and turnover return plant N to soil organic N, with equal subtraction/addition.

Function: inventory transfers

Actual inputs: crop_litter_rate, crop_seed_biomass, crop_seed_n, p_area, plant_new, plant_slot, st_biomass, st_plant_n

- `plant_replaced_n` (Replacement residue N, g N): `st_plant_n if plant_new>0 else 0`
- `plant_replaced_b` (Replacement dry matter, g DM): `st_biomass if plant_new>0 else 0`
- `plant_litter_fraction` (Daily turnover fraction, 1): `1-exp(-crop_litter_rate) if plant_slot>0 else 0`
- `plant_litter_n` (Turnover residue N, g N): `(st_plant_n-plant_replaced_n)*plant_litter_fraction`
- `plant_litter_b` (Turnover dry matter, g DM): `(st_biomass-plant_replaced_b)*plant_litter_fraction`
- `planting_n` (External transplant N, g N): `plant_new*crop_seed_n*p_area`
- `planting_b` (Transplant dry matter, g DM): `plant_new*crop_seed_biomass*p_area`
- `plant_n_before` (Plant N before growth, g N): `st_plant_n-plant_replaced_n-plant_litter_n+planting_n`
- `biomass_before` (Dry matter before growth, g DM): `st_biomass-plant_replaced_b-plant_litter_b+planting_b`

## Roots, canopy and post-cut structure

Annual canopy follows a phenological envelope; regrowth/perennial canopy recovers with thermal time. Dormant canopy declines exponentially while roots persist. Cutting reduces canopy; terminal harvest clears roots/canopy.

Function: root persistence / canopy envelope

Actual inputs: crop_gdd_maturity, crop_max_canopy, crop_min_canopy, crop_root_initial, crop_root_max, crop_root_rate, crop_senescence_rate, gdd_new, growth_phase, pi, plant_cut, plant_kind, plant_new, plant_slot, plant_terminal, season_activity, st_canopy, st_root_depth, temperature_activity

- `root_growing` (Root depth during growth, m): `clamp(max(0 if plant_new>0 else st_root_depth,crop_root_initial+crop_root_rate*gdd_new),crop_root_initial,crop_root_max) if plant_slot>0 else 0`
- `canopy_target` (Thermal-time canopy target, 1): `clamp(crop_max_canopy*sin(pi*growth_phase),crop_min_canopy,crop_max_canopy) if plant_kind==0 else crop_min_canopy+(crop_max_canopy-crop_min_canopy)*(1-exp(-4*gdd_new/crop_gdd_maturity))`
- `canopy_growing` (Canopy during growth, 1): `canopy_target if season_activity>0 and temperature_activity>0 else st_canopy*exp(-crop_senescence_rate) if plant_slot>0 else 0`
- `root_new` (Committed root depth, m): `0 if plant_terminal>0 else root_growing`
- `canopy_new` (Committed canopy, 1): `0 if plant_terminal>0 else canopy_growing*(1-plant_cut)`

## Water boundary and same-day preharvest roots/canopy

Calendar-derived preharvest roots and canopy drive same-day ET. Post-harvest structures commit to the next day; original water boundaries and independent balances remain in force.

Function: Water volume superposition / evapotranspiration allocation

Actual inputs: canopy_growing, p_evap_fraction, p_soil_depth, pet_mm, rain_mm, root_growing, soil_water_mm, st_soil_water

- `water_available` (Soil water content in the layer before evapotranspiration, mm): `st_soil_water + soil_water_mm + rain_mm`
- `root_factor` (Proportion of soil layers accessible to roots, 1): `clamp(root_growing / p_soil_depth, 0, 1)`
- `pot_trans` (Potential transpiration depth, mm): `pet_mm * canopy_growing`
- `soil_evap` (Potential bare soil evaporation, mm): `pet_mm * (1 - canopy_growing) * p_evap_fraction`

## Soil carbon and nitrogen storage

Each soil nitrogen pool from the previous day is added separately to the corresponding form of nitrogen input on the current day, forming the pre-reaction stock. The three nitrogen forms are treated distinctly; COD maintains a separate mass pool. Independent DNDC-validated daily tables are not superimposed onto the soil state here.

Function: Inventory + Daily Input

Actual inputs: plant_litter_n, plant_replaced_n, soil_cod_in, soil_nh_in, soil_org_in, st_soil_cod, st_soil_nh, st_soil_no, st_soil_org

- `org_pool` (Current day's organic nitrogen pool, g N): `st_soil_org+soil_org_in+plant_litter_n+plant_replaced_n`
- `nh_pool` (Daily ammonium nitrogen pool, g N): `st_soil_nh+soil_nh_in`
- `no_pool` (Current day's nitrate nitrogen pool, g N): `st_soil_no`
- `cod_pool` (Daily COD Inventory, g COD): `st_soil_cod+soil_cod_in`

## Radiation growth and N demand

Actual canopy, solar radiation, temperature and water determine new growth potential. Tissue N fraction sets demand; accessible root-zone mineral N limits supply.

Function: RUE × canopy × temperature × water

Actual inputs: canopy_growing, crop_plant_n_frac, crop_root_access_coeff, crop_rue, nh_available, no_available, p_area, p_soil_depth, root_growing, season_activity, solar_mj_m2_d, temperature_activity, water_stress

- `growth_potential` (Potential new dry matter, g DM): `solar_mj_m2_d*crop_rue*canopy_growing*p_area*water_stress*season_activity*temperature_activity`
- `n_demand` (Daily crop N demand, g N): `growth_potential*crop_plant_n_frac`
- `root_access` (Root-zone depth fraction, 1): `clamp(root_growing/p_soil_depth,0,1)`
- `n_supply` (Accessible root-zone N, g N): `(nh_available+no_available)*crop_root_access_coeff*root_access`

## Water/N-limited uptake and growth

Uptake transfers soil mineral N into physical plant inventory. Cumulative uptake is a diagnostic; only exported harvest is an external plant N sink.

Function: min(demand,supply,inventory)

Actual inputs: growth_potential, n_demand, n_supply, nh_available, no_available

- `crop_uptake` (Daily actual crop N uptake, g N): `min(n_demand,n_supply,nh_available+no_available)`
- `uptake_no` (Nitrate uptake, g N): `crop_uptake*no_available/max(nh_available+no_available,1e-9)`
- `uptake_nh` (Ammonium uptake, g N): `crop_uptake-uptake_no`
- `growth_actual` (Actual new dry matter, g DM): `growth_potential if n_demand<=1e-9 else growth_potential*min(1,crop_uptake/n_demand)`
- `n_stress` (N stress, 1): `0 if n_demand<=1e-9 else 1-crop_uptake/n_demand`

## Harvest export, residues and regrowth

Cuts remove a fraction of shoots; terminal harvest clears the whole plant, returning roots and nonexported portions to organic N. Harvest residues enter next-day soil storage. Perennials are not automatically cleared at active-season end.

Function: proportional stock partition

Actual inputs: biomass_before, crop_export_fraction, crop_shoot_fraction, crop_uptake, gdd_new, growth_actual, plant_age, plant_cut, plant_cut_export, plant_kind, plant_n_before, plant_slot, plant_terminal

- `plant_n_preharvest` (Preharvest plant N, g N): `plant_n_before+crop_uptake`
- `biomass_preharvest` (Preharvest dry matter, g DM): `biomass_before+growth_actual`
- `harvest_remove_fraction` (Whole-plant removal fraction, 1): `1 if plant_terminal>0 else crop_shoot_fraction*plant_cut`
- `harvest_export_fraction` (Whole-plant export fraction, 1): `crop_shoot_fraction*crop_export_fraction if plant_terminal>0 else crop_shoot_fraction*plant_cut*plant_cut_export`
- `harvest_export_n` (Harvest-exported N, g N): `plant_n_preharvest*harvest_export_fraction`
- `harvest_residue_n` (Harvest residue N, g N): `plant_n_preharvest*harvest_remove_fraction-harvest_export_n`
- `harvest_biomass` (Exported dry matter, g DM): `biomass_preharvest*harvest_export_fraction`
- `plant_n_new` (Committed plant N inventory, g N): `plant_n_preharvest*(1-harvest_remove_fraction)`
- `biomass_new` (Committed standing dry matter, g DM): `biomass_preharvest*(1-harvest_remove_fraction)`
- `gdd_committed` (Committed developmental thermal time, ℃·d): `0 if plant_terminal>0 or (plant_kind>0 and plant_cut>0) else gdd_new`
- `plant_slot_new` (Committed plant period, 1): `0 if plant_terminal>0 else plant_slot`
- `plant_age_new` (Committed plant age, d): `0 if plant_terminal>0 else plant_age`

## Solute transport after nitrogen uptake

The remaining nitrogen after daily reactions and root uptake is treated as a well-mixed single-layer reservoir. Flushing fraction = 1 − exp(−drainage / remaining water storage); nitrate nitrogen is exported at this fraction, while ammonium nitrogen is further scaled by a mobility coefficient. Exported and retained nitrogen are summed to reconstruct the pre-migration stock; spatial advection–dispersion equations are not solved.

Function: Perfect mixing flush fraction

Actual inputs: bottom_drain, harvest_residue_n, nh_available, no_available, org_after, p_nh_mobile, uptake_nh, uptake_no, water_new

- `wash_fraction` (Current day's flushing fraction, 1): `1-exp(-bottom_drain/max(water_new,1e-9))`
- `leach_no` (Nitrate leaching, g N): `(no_available-uptake_no)*wash_fraction`
- `leach_nh` (Ammonium nitrogen leaching, g N): `(nh_available-uptake_nh)*wash_fraction*p_nh_mobile`
- `leach_day` (Current day's total nitrogen leaching loss, g N): `leach_no+leach_nh`
- `soil_no_new` (Next-day soil nitrate nitrogen, g N): `no_available-uptake_no-leach_no`
- `soil_nh_new` (Soil ammonium nitrogen on next day, g N): `nh_available-uptake_nh-leach_nh`
- `soil_org_new` (Next-day soil organic nitrogen, g N): `org_after+harvest_residue_n`

## State update and whole-system mass balance

Inventory includes plant N. Inputs are wastewater and transplants; exports are harvest, gas and leaching. Cumulative uptake is internal and is not added as an external sink.

Function: Mass conservation / submission of next-day state

Actual inputs: crop_uptake, feed_n, gas_day, harvest_export_n, harvest_residue_n, initial_n, leach_day, plant_litter_n, plant_n_new, plant_replaced_n, planting_n, sludge_new, soil_nh_new, soil_no_new, soil_org_new, st_cum_crop, st_cum_gas, st_cum_harvest, st_cum_input, st_cum_leach, st_cum_plant_input, st_cum_residue, tank_liquid_n

- `stock_new` (System nitrogen pool, g N): `tank_liquid_n+sludge_new+soil_org_new+soil_nh_new+soil_no_new+plant_n_new`
- `cum_input` (Cumulative nitrogen input, g N): `st_cum_input+feed_n`
- `cum_crop` (Cumulative crop nitrogen uptake, g N): `st_cum_crop+crop_uptake`
- `cum_gas` (Cumulative gaseous losses, g N): `st_cum_gas+gas_day`
- `cum_leach` (Cumulative leached nitrogen, g N): `st_cum_leach+leach_day`
- `n_residual` (Cumulative nitrogen balance residual, g N): `initial_n+cum_input+cum_plant_input-stock_new-cum_harvest-cum_gas-cum_leach`
- `cum_harvest` (Cumulative harvest-exported N, g N): `st_cum_harvest+harvest_export_n`
- `cum_plant_input` (Cumulative transplant N input, g N): `st_cum_plant_input+planting_n`
- `cum_residue` (Cumulative returned residue N (internal), g N): `st_cum_residue+plant_litter_n+plant_replaced_n+harvest_residue_n`
