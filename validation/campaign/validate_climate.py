"""用独立PyEt实现核对派生ET0；不会用模拟输出当实测真值。"""
from __future__ import annotations
import json,math
from pathlib import Path
import numpy as np,pandas as pd,pyet
from climate import et0,solar_mj,daily_calendar
from reference_data import SITES
ROOT=Path(__file__).resolve().parent

def main():
 records=[]
 for site in SITES:
  data=json.loads((ROOT/f'data/raw/nasa_power_{site["code"]}_2023.json').read_text(encoding='utf-8'))
  values=data['properties']['parameter'];days=daily_calendar(data,2023);index=pd.to_datetime(days)
  series=lambda key:pd.Series([values[key][d] for d in days],index=index,dtype=float)
  scale=solar_mj(1,data['parameters']['ALLSKY_SFC_SW_DWN']['units'])
  elevation=data['geometry']['coordinates'][2]
  reference=pyet.pm_fao56(tmean=series('T2M'),wind=series('WS2M'),rs=series('ALLSKY_SFC_SW_DWN')*scale,tmax=series('T2M_MAX'),tmin=series('T2M_MIN'),rh=series('RH2M'),pressure=series('PS'),elevation=elevation,lat=math.radians(site['latitude']))
  computed=np.array([et0(i+1,site['latitude'],elevation,values['T2M_MIN'][day],values['T2M_MAX'][day],values['T2M'][day],values['RH2M'][day],values['WS2M'][day],values['PS'][day],values['ALLSKY_SFC_SW_DWN'][day]*scale) for i,day in enumerate(days)])
  import csv
  with (ROOT/f'data/climate/{site["code"]}_2023.csv').open(encoding='utf-8-sig') as file:csv_values=np.array([float(r['pet_mm']) for r in csv.DictReader(file)])
  csv_error=float(np.max(np.abs(csv_values-reference.values)))
  error=float(np.max(np.abs(computed-reference.values)))
  records.append(dict(region=site['code'],days=len(days),max_abs_difference_mm_d=error,csv_max_abs_difference_mm_d=csv_error,passed=error<1e-6 and csv_error<1e-6))
 report=dict(reference='PyEt '+pyet.__version__+' FAO56 daily PM',evaluation_type='independent_implementation_same_FAO_equations_not_field_ET_measurement',regions=len(records),days=sum(r['days'] for r in records),cases=records,passed=all(r['passed'] for r in records))
 (ROOT/'results/et0_independent_validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'regions':len(records),'max_abs_difference_mm_d':max(r['max_abs_difference_mm_d'] for r in records),'passed':report['passed']}))
 return int(not report['passed'])

if __name__=='__main__':raise SystemExit(main())
