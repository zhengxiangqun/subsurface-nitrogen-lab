/** Group committed physical inventory and external destinations without double counting. */
export function nitrogenFates(massStates: string[], state: Record<string,number>, managed: boolean) {
  const systemInventory=massStates.reduce((sum,key)=>sum+state[key],0);
  const plantInventory=managed?state.st_plant_n:0;
  const otherInventory=managed?massStates.filter(key=>key!=='st_plant_n').reduce((sum,key)=>sum+state[key],0):systemInventory;
  const harvestExport=managed?state.st_cum_harvest:0;
  const plantGroup=plantInventory+harvestExport;
  const cropDestination=managed?plantGroup:state.st_cum_crop;
  const diverted=state.st_cum_diverted||0;
  const total=otherInventory+cropDestination+state.st_cum_gas+state.st_cum_leach+diverted;
  return {systemInventory,otherInventory,plantInventory,harvestExport,plantGroup,cropDestination,diverted,total};
}
