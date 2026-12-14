"""下载NASA POWER逐日真实网格驱动，保留原始响应与单位；派生FAO56 ET0。"""
from __future__ import annotations
import argparse,csv,json,math,time,urllib.parse,urllib.request
from datetime import date,timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
from reference_data import SITES,SOURCES,SOILS,PLANTS

ROOT=Path(__file__).resolve().parent
PARAMS='T2M,T2M_MAX,T2M_MIN,RH2M,WS2M,PS,ALLSKY_SFC_SW_DWN,PRECTOTCORR'

def solar_mj(value,unit):
 if unit=='MJ/m^2/day':return value
 if unit in ('kW-hr/m^2/day','kWh/m^2/day'):return value*3.6
 raise ValueError('Unrecognized radiation unit: '+unit)

def daily_calendar(data,year):
 start=date(year,1,1);end=date(year+1,1,1)
 expected=[(start+timedelta(days=i)).strftime('%Y%m%d') for i in range((end-start).days)]
 fields=data['properties']['parameter'];units=data['parameters']
 for key in PARAMS.split(','):
  if sorted(fields[key])!=expected:raise ValueError('Incomplete/invalid calendar: '+key)
 for key,allowed in {'T2M':('C',),'T2M_MAX':('C',),'T2M_MIN':('C',),'RH2M':('%',),'WS2M':('m/s',),'PS':('kPa',),'PRECTOTCORR':('mm/day',)}.items():
  if units[key]['units'] not in allowed:raise ValueError('Unrecognized driver unit: '+key)
 return expected

def et0(day,latitude,elevation,tmin,tmax,tmean,rh,wind,pressure,solar):
 """FAO56日步Penman-Monteith；RHmean方法估算ea；G=0。"""
 es=lambda t:.6108*math.exp(17.27*t/(t+237.3))
 saturation=(es(tmin)+es(tmax))/2
 ea=saturation*rh/100
 delta=4098*es(tmean)/(tmean+237.3)**2
 gamma=.000665*pressure
 lat=math.radians(latitude);dr=1+.033*math.cos(2*math.pi*day/365)
 dec=.409*math.sin(2*math.pi*day/365-1.39)
 ws=math.acos(max(-1,min(1,-math.tan(lat)*math.tan(dec))))
 ra=24*60/math.pi*.0820*dr*(ws*math.sin(lat)*math.sin(dec)+math.cos(lat)*math.cos(dec)*math.sin(ws))
 clear=(.75+2e-5*elevation)*ra
 cloud=1.35*max(.3,min(1,solar/max(clear,1e-9)))-.35
 rnl=4.903e-9*((tmin+273.16)**4+(tmax+273.16)**4)/2*(.34-.14*math.sqrt(max(0,ea)))*max(.05,cloud)
 rn=.77*solar-rnl
 return max(0,(.408*delta*rn+gamma*900/(tmean+273)*wind*(saturation-ea))/(delta+gamma*(1+.34*wind)))

def fetch(site,year):
 folder=ROOT/'data/raw';folder.mkdir(parents=True,exist_ok=True)
 path=folder/f'nasa_power_{site["code"]}_{year}.json'
 query=dict(parameters=PARAMS,community='AG',longitude=site['longitude'],latitude=site['latitude'],start=f'{year}0101',end=f'{year}1231',format='JSON')
 url='https://power.larc.nasa.gov/api/temporal/daily/point?'+urllib.parse.urlencode(query)
 try:
  if path.exists():data=json.loads(path.read_text(encoding='utf-8'))
  else:
   error=None
   for attempt in range(3):
    try:
     with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'NitrogenResearch/1.0'}),timeout=90) as response:data=json.load(response)
     error=None;break
    except Exception as exc:error=exc;time.sleep(2*(attempt+1))
   if error:raise error
   path.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
  fields=data['properties']['parameter'];units=data['parameters'];days=daily_calendar(data,year)
  if len(days)!=(366 if year%4==0 and (year%100!=0 or year%400==0) else 365):raise ValueError('日数不完整')
  radiation_unit=units['ALLSKY_SFC_SW_DWN']['units']
  scale=solar_mj(1,radiation_unit)
  rows=[]
  for index,date in enumerate(days,1):
   values={key:float(fields[key][date]) for key in PARAMS.split(',')}
   if any(not math.isfinite(v) or v<=-900 for v in values.values()):raise ValueError('缺测值，不能自动填造：'+date)
   solar=values['ALLSKY_SFC_SW_DWN']*scale
   pet=et0(index,site['latitude'],data['geometry']['coordinates'][2],values['T2M_MIN'],values['T2M_MAX'],values['T2M'],values['RH2M'],values['WS2M'],values['PS'],solar)
   rows.append(dict(day=index,date=date,temperature_c=values['T2M'],rain_mm=values['PRECTOTCORR'],pet_mm=pet,solar_mj_m2_d=solar))
  out=ROOT/'data/climate';out.mkdir(exist_ok=True)
  with (out/f'{site["code"]}_{year}.csv').open('w',encoding='utf-8-sig',newline='') as file:
   writer=csv.DictWriter(file,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
  return dict(**site,climate_status='downloaded_gridded_data',year=year,days=len(rows),url=url,raw_file=path.relative_to(ROOT).as_posix(),radiation_original_unit=radiation_unit,solar_scale=scale,min_temperature_c=min(r['temperature_c'] for r in rows),subzero_days=sum(r['temperature_c']<0 for r in rows),subzero_definition='daily mean T2M < 0 C; not Tmin',soil_status='see soil_profiles.json for common-pixel stock and coverage quality',blackwater_status='local_measurements_missing',greywater_status='local_measurements_missing',plants_status='FAO_root_reference_generic_physiology')
 except Exception as exc:return dict(**site,climate_status='failed',error=str(exc),url=url,soil_status='not_obtained',blackwater_status='local_measurements_missing',greywater_status='local_measurements_missing')

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--year',type=int,default=2023);ap.add_argument('--workers',type=int,default=3);args=ap.parse_args()
 records=[]
 with ThreadPoolExecutor(max_workers=min(4,args.workers)) as pool:
  for future in as_completed([pool.submit(fetch,site,args.year) for site in SITES]):
   item=future.result();records.append(item);print(item['code'],item['climate_status'],flush=True)
   (ROOT/'data/coverage.json').write_text(json.dumps(sorted(records,key=lambda r:r['code']),ensure_ascii=False,indent=2),encoding='utf-8')
 (ROOT/'data/source_registry.json').write_text(json.dumps(SOURCES,ensure_ascii=False,indent=2),encoding='utf-8')
 (ROOT/'data/reference_profiles.json').write_text(json.dumps(dict(soils=SOILS,plants=PLANTS),ensure_ascii=False,indent=2),encoding='utf-8')
 return int(any(r['climate_status']=='failed' for r in records))

if __name__=='__main__':raise SystemExit(main())
