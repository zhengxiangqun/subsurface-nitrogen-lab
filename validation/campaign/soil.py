"""通过官方WCS提取参考点附近4×4 km窗口；原始GeoTIFF与单位可追溯。"""
from __future__ import annotations
import argparse,io,json,math,time,urllib.parse,urllib.request
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import numpy as np
from PIL import Image
from reference_data import SITES

ROOT=Path(__file__).resolve().parent
DEPTHS=[('0-5cm',5),('5-15cm',10),('15-30cm',15)]
# 原图整数乘factor后得到unit；使用官方单位表，不把cg/kg当作g/kg。
PROPERTIES={
 'sand':(.1,'percent'), 'silt':(.1,'percent'), 'clay':(.1,'percent'),
 'bdod':(10.,'kg/m3'), 'nitrogen':(.01,'g/kg'), 'soc':(.1,'g/kg'), 'phh2o':(.1,'pH'),
}

def request(site,prop,depth):
 folder=ROOT/'data/raw/soilgrids';folder.mkdir(parents=True,exist_ok=True)
 path=folder/f'{site["code"]}_{prop}_{depth}_mean.tif'
 x=6378137*math.radians(site['longitude'])
 y=6378137*math.log(math.tan(math.pi/4+math.radians(site['latitude'])/2))
 # 使用EPSG:3857避免EPSG:4326的轴顺序歧义；单位为米。
 params=[('map',f'/map/{prop}.map'),('SERVICE','WCS'),('VERSION','2.0.1'),('REQUEST','GetCoverage'),
         ('COVERAGEID',f'{prop}_{depth}_mean'),('FORMAT','GEOTIFF_INT16'),
         ('SUBSET',f'X({x-2000},{x+2000})'),('SUBSET',f'Y({y-2000},{y+2000})'),
         ('SUBSETTINGCRS','http://www.opengis.net/def/crs/EPSG/0/3857'),('OUTPUTCRS','http://www.opengis.net/def/crs/EPSG/0/3857')]
 url='https://maps.isric.org/mapserv?'+urllib.parse.urlencode(params)
 if path.exists():data=path.read_bytes()
 else:
  error=None
  for attempt in range(2):
   try:
    with urllib.request.urlopen(url,timeout=60) as response:data=response.read()
    if data[:2] not in (b'II',b'MM'):raise ValueError('服务未返回GeoTIFF')
    error=None;break
   except Exception as exc:error=exc;time.sleep(2+attempt*2)
  if error:raise error
  path.write_bytes(data)
 arr=np.asarray(Image.open(io.BytesIO(data)),dtype=float)
 # WCS重投影将未覆盖/掩膜像元输出为0；不能把这些0计入质地平均。
 # 三质地分量的合计另做95～105%检查，不能用归一化掩盖掩膜错误。
 valid=arr[(arr>0)&(arr<32000)]
 if not valid.size or valid.max()==0:raise ValueError('窗口全为缺失/掩膜，不填造数值')
 scale,unit=PROPERTIES[prop]
 return dict(property=prop,depth=depth,raw_mean=float(valid.mean()),value=float(valid.mean()*scale),unit=unit,scale=scale,
             valid_pixels=int(valid.size),total_pixels=int(arr.size),status='gridded_prediction_not_field_measurement',url=url,file=str(path.relative_to(ROOT)))

def site_data(site):
 result=dict(code=site['code'],name_zh=site['name_zh'],latitude=site['latitude'],longitude=site['longitude'],
             footprint='4x4 km EPSG3857 window near modeler-selected climate point',license='CC-BY-4.0',source='SoilGrids 2.0 mean predictions',layers=[],errors=[])
 for depth,_ in DEPTHS:
  for prop in PROPERTIES:
   try:result['layers'].append(request(site,prop,depth))
   except Exception as exc:result['errors'].append(dict(property=prop,depth=depth,error=str(exc)))
 result['common_pixel_coverage']=[];stock_per_area=0.
 for depth,thickness in DEPTHS:
  layers=[r for r in result['layers'] if r['depth']==depth]
  if len(layers)!=len(PROPERTIES):continue
  arrays={r['property']:np.asarray(Image.open(ROOT/r['file']),dtype=float) for r in layers}
  if len({a.shape for a in arrays.values()})!=1:
   result['errors'].append(dict(error='同深度栅格形状不一致，禁止直接相乘'));continue
  common=np.logical_and.reduce([(a>0)&(a<32000) for a in arrays.values()])
  if not common.any():result['errors'].append(dict(error='属性间没有共同有效像元'));continue
  for layer in layers:
   layer['individual_mask_value']=layer['value']
   layer['value']=float(arrays[layer['property']][common].mean()*PROPERTIES[layer['property']][0])
  fraction=float(common.mean())
  result['common_pixel_coverage'].append(dict(depth=depth,valid=int(common.sum()),total=int(common.size),fraction=fraction))
  # 先逐像元N×容重，再平均并逐层积分；不能平均N×平均容重。
  stock_per_area+=float((arrays['nitrogen'][common]*.01*arrays['bdod'][common]*10).mean())*thickness/100
 result['total_n_stock_g_m2_0_30cm']=stock_per_area
 result['ground_footprint_approx_m']=4000*math.cos(math.radians(site['latitude']))
 result['spatial_coverage_quality']='low_valid_fraction' if any(r['fraction']<.5 for r in result['common_pixel_coverage']) else 'at_least_half_common_valid'
 result['topsoil_0_30cm']={}
 for prop in PROPERTIES:
  values=[r for r in result['layers'] if r['property']==prop]
  if len(values)==3:result['topsoil_0_30cm'][prop]=sum(r['value']*dict(DEPTHS)[r['depth']] for r in values)/30
 texture=result['topsoil_0_30cm']
 if all(k in texture for k in ('sand','silt','clay')):
  result['texture_sum_pct']=sum(texture[k] for k in ('sand','silt','clay'))
  if not 95<=result['texture_sum_pct']<=105:result['errors'].append(dict(error='质地比例和不在95～105%；不得当作可用的标准化土样'))
 result['status']='complete_gridded_profile' if len(result['layers'])==21 and len(result['common_pixel_coverage'])==3 and not result['errors'] else 'partial_or_unavailable'
 return result

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--workers',type=int,default=4);args=ap.parse_args()
 records=[]
 with ThreadPoolExecutor(max_workers=min(6,args.workers)) as pool:
  for future in as_completed([pool.submit(site_data,s) for s in SITES]):
   row=future.result();records.append(row)
   (ROOT/'data/soil_profiles.json').write_text(json.dumps(sorted(records,key=lambda r:r['code']),ensure_ascii=False,indent=2),encoding='utf-8')
   print(row['code'],row['status'],len(row['layers']),flush=True)
 return int(any(r['status']!='complete_gridded_profile' for r in records))

if __name__=='__main__':raise SystemExit(main())
