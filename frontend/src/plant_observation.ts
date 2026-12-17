/** Describe recorded computations; never infer missing days or change a model. */
export type PlantRow = Record<string, number>;
export function uptakeStatus(r: PlantRow): string {
  if (!Number.isFinite(r.crop_uptake)) return 'unknown';
  if (r.crop_uptake > 0) return 'uptake';
  if (r.crop_uptake !== 0) return 'custom';
  if (r.plant_slot === 0 && r.root_growing === 0 && r.n_demand === 0) return 'bare';
  if (r.calendar_slot === 0 && r.plant_slot > 0) return 'dormant';
  if (r.season_activity === 0) return 'inactive';
  if (r.temperature_activity === 0) return 'cold';
  if (r.water_stress === 0) return 'dry';
  if (r.n_demand === 0) return 'no-demand';
  if (r.n_supply === 0) return 'no-supply';
  return 'custom';
}
export function plantSeries(history: PlantRow[], field: string) {
  const rows = [...history].sort((a,b)=>a.day-b.day);
  const firstPositive = rows.find(r=>Number.isFinite(r[field]) && r[field]>0)?.day;
  let initialZeroEnd=0;
  const groups: {start:number;end:number;status:string}[]=[];
  for (const r of rows) {
    if (r.day!==initialZeroEnd+1 || r[field]!==0) break;
    initialZeroEnd=r.day;
    const status=uptakeStatus(r),last=groups.at(-1);
    if(last?.status===status) last.end=r.day;
    else groups.push({start:r.day,end:r.day,status});
  }
  return {firstPositive,initialZeroEnd,groups};
}
export function showStandingPlant(state: PlantRow, managed: boolean) {
  return !managed || state.st_plant_slot>0 || state.st_biomass>0 || state.st_plant_n>0;
}
