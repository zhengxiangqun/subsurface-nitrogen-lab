"""Parse public MEE rural mixed wastewater generation coefficients, not black/grey observations."""
import json,re,urllib.request,csv,hashlib
from pathlib import Path
from pypdf import PdfReader
ROOT=Path(__file__).resolve().parent
URL='https://www.mee.gov.cn/uplodfile/%E9%99%843%E7%94%9F%E6%B4%BB%E6%BA%90-%E9%99%84%E8%A1%A8%20%E7%94%9F%E6%B4%BB%E6%BA%90%E4%BA%A7%E6%8E%92%E6%B1%A1%E7%B3%BB%E6%95%B0%E6%89%8B%E5%86%8C.pdf'
def main():
 raw=ROOT/'data/raw/mee_living_source_coefficients.pdf'
 if not raw.exists():
  with urllib.request.urlopen(URL,timeout=90) as response:raw.write_bytes(response.read())
 reader=PdfReader(raw);records=[]
 provinces=['黑龙江','内蒙古','北京','天津','河北','山西','辽宁','吉林','上海','江苏','浙江','安徽','福建','江西','山东','河南','湖北','湖南','广东','广西','海南','重庆','四川','贵州','云南','西藏','陕西','甘肃','青海','宁夏','新疆']
 pattern=re.compile(r'(?<!\d)(\d{6})\s+([^\d]+?)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)')
 for page_index,page in enumerate(reader.pages):
  if page_index<13:continue
  text=page.extract_text()
  if '表 2-2' in text or '表2-2' in text:break
  for match in pattern.finditer(text):
   code,name,*values=match.groups();compact=re.sub(r'\s+','',name)
   province=next((p for p in provinces if compact.startswith(p)),None)
   if not province:continue
   q,cod,nh,tn,tp=map(float,values)
   if not q>0 or not 0<=nh<=tn or min(cod,tn,tp)<0:raise ValueError('Invalid parsed coefficient '+code)
   records.append(dict(code=code,province=province,city=compact[len(province):],q_l_person_d=q,cod_g_person_d=cod,nh_g_person_d=nh,tn_g_person_d=tn,tp_g_person_d=tp,derived_tn_mg_l=tn/q*1000,derived_cod_mg_l=cod/q*1000,pdf_page_1based=page_index+1,source=URL,data_grade='official_mixed_rural_generation_coefficient_not_individual_measurement'))
 if len({r['province'] for r in records})!=31 or len({r['code'] for r in records})!=len(records):raise ValueError('Coverage/duplicate code check failed')
 (ROOT/'data/official_rural_coefficients.json').write_text(json.dumps(dict(source=URL,sha256=hashlib.sha256(raw.read_bytes()).hexdigest(),provinces=31,records=records),ensure_ascii=False,indent=2),encoding='utf-8')
 with (ROOT/'data/official_rural_coefficients.csv').open('w',encoding='utf-8-sig',newline='') as out:
  writer=csv.DictWriter(out,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
 print('Parsed',len(records),'city coefficients; provinces',len({r['province'] for r in records}))
 print(records[0]);print(records[-1])
if __name__=='__main__':main()
