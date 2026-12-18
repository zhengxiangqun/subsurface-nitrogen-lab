// All three readings use one committed record, never a mixture of partial days.
export function tnBoundary(history:Record<string,number>[],area:number){
 const r=history.at(-1);if(!r)return null;
 const water=r.soil_water_mm*area;
 const n=r.soil_org_in+r.soil_nh_in+r.soil_no_in;
 return {day:r.day,pool:r.tank_tn_3,outlet:r.septic_q3>0?r.third_effluent_tn:null,
  field:water>0?n*1000/water:null,water,n,outletWater:r.septic_q3};
}
