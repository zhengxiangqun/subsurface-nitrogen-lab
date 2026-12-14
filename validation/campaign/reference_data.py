"""公开参考资料与明示的情景选择；不是逐省实测数据库。"""
from __future__ import annotations
import math

SOURCES = {
 'nasa_power': {'url':'https://power.larc.nasa.gov/docs/services/api/temporal/daily/', 'type':'gridded_climate', 'note':'2023指定点逐日网格数据；非省均值/气象站实测'},
 'regional_wastewater': {'url':'https://doi.org/10.3390/su10082597','type':'regional_design_reference','location':'Tables 1 and 2','note':'六区域混合污水COD和水量设计范围；不提供逐省黑灰水分流实测TN'},
 'national_tn': {'url':'https://hjgcjsxb.org.cn/article/doi/10.12153/j.issn.1674-991X.20210829','type':'national_design_reference','note':'文中援引GB 51347—2019混合污水TN 20～40 mg/L；不作为各省实测黑水TN'},
 'black_grey': {'url':'https://www.unicef.cn/media/23076/file/WASH%20Handbook-%20Rural%20Domestic%20Wastewater%20Treatment.pdf','type':'general_reference','note':'黑灰水水量比例的通用背景；氮比例另列为模型假设'},
 'soil_carsel': {'url':'https://www.ars.usda.gov/arsuserfiles/20360500/pdf_pubs/P1435.pdf','type':'texture_class_reference','location':'Table 13-1, after Carsel & Parrish 1988','note':'国际质地类平均水力参数，非中国逐省土壤测值'},
 'fao_root': {'url':'https://www.fao.org/4/x0490e/x0490e0e.htm','type':'plant_reference','location':'Table 22','note':'有效根深范围；生物量氮含量、RUE等仍为独立模型假设'},
 'fao_et0': {'url':'https://www.fao.org/4/x0490e/x0490e06.htm','type':'derived_method','note':'FAO56 Penman-Monteith；日均湿度估算实际水汽压'},
 'soilgrids': {'url':'https://dev-docs.isric.containers.wur.nl/globaldata/soilgrids/','type':'gridded_soil','note':'官方公告REST暂时停用，尝试WCS替代，获取失败不能填成实测数据'},
}

# 点位是建模者为区域气候抽样设定的近似经纬度，不代表省均值。
_SITES = '''BJ|北京|Beijing|Miyun|40.377|116.835|north
TJ|天津|Tianjin|Jizhou|40.050|117.400|north
HE|河北|Hebei|Zhengding|38.145|114.568|north
SX|山西|Shanxi|Qingxu|37.607|112.358|north
NM|内蒙古|Inner Mongolia|Horinger|40.381|111.821|northeast
LN|辽宁|Liaoning|Xinmin|41.990|122.820|northeast
JL|吉林|Jilin|Yitong|43.348|125.300|northeast
HL|黑龙江|Heilongjiang|Wuchang|44.922|127.160|northeast
SH|上海|Shanghai|Chongming|31.621|121.397|southeast
JS|江苏|Jiangsu|Jurong|31.944|119.165|southeast
ZJ|浙江|Zhejiang|Deqing|30.539|119.977|southeast
AH|安徽|Anhui|Feixi|31.706|117.157|central_south
FJ|福建|Fujian|Minhou|26.151|119.131|southeast
JX|江西|Jiangxi|Jinxian|28.377|116.240|central_south
SD|山东|Shandong|Shouguang|36.855|118.791|north
HA|河南|Henan|Zhongmou|34.719|113.976|central_south
HB|湖北|Hubei|Huangpi|30.881|114.375|central_south
HN|湖南|Hunan|Changsha County|28.246|113.081|central_south
GD|广东|Guangdong|Zengcheng|23.261|113.810|southeast
GX|广西|Guangxi|Wuming|23.161|108.277|southwest
HI|海南|Hainan|Dingan|19.681|110.359|southeast
CQ|重庆|Chongqing|Tongnan|30.192|105.841|southwest
SC|四川|Sichuan|Pixian|30.811|103.902|southwest
GZ|贵州|Guizhou|Qingzhen|26.557|106.470|southwest
YN|云南|Yunnan|Anning|24.922|102.485|southwest
XZ|西藏|Tibet|Quxu|29.359|90.743|southwest
SN|陕西|Shaanxi|Yangling|34.273|108.083|northwest
GS|甘肃|Gansu|Yuzhong|35.844|104.114|northwest
QH|青海|Qinghai|Huangzhong|36.500|101.570|northwest
NX|宁夏|Ningxia|Yongning|38.277|106.253|northwest
XJ|新疆|Xinjiang|Changji|44.014|87.308|northwest
HK|香港|Hong Kong|Kam Tin reference point|22.441|114.063|southeast
MO|澳门|Macao|Coloane reference point|22.119|113.559|southeast
TW|台湾|Taiwan|Yilan reference point|24.753|121.749|southeast'''
SITES=[]
for line in _SITES.splitlines():
 code,zh,en,site,lat,lon,region=line.split('|')
 SITES.append(dict(code=code,name_zh=zh,name_en=en,reference_area=site,latitude=float(lat),longitude=float(lon),wastewater_region=region,site_status='modeler_selected_reference_point',wastewater_assignment='regional_proxy_not_local_measurement'))

# COD mg/L，水量L/(人·日)：论文的设计区域参考；划区不补造实测值。
WASTEWATER = {
 'northeast':dict(cod_range=[200,450],q_design=65),
 'north':dict(cod_range=[200,450],q_design=60),
 'northwest':dict(cod_range=[100,400],q_design=45),
 'southeast':dict(cod_range=[150,450],q_design=90),
 'central_south':dict(cod_range=[100,300],q_design=65),
 'southwest':dict(cod_range=[150,400],q_design=60),
}

SOILS=[]
for key,zh,tr,ts,alpha,n,ks_cm_d in [
 ('sandy_loam','砂壤土',.065,.41,.075,1.89,106.1),
 ('loam','壤土',.078,.43,.036,1.56,24.96),
 ('clay_loam','黏壤土',.095,.41,.019,1.31,6.24),
]:
 def theta(head_cm):return tr+(ts-tr)/(1+(alpha*head_cm)**n)**(1-1/n)
 SOILS.append(dict(key=key,name_zh=zh,theta_r=tr,theta_s=ts,vg_n=n,alpha_per_cm=alpha,ks_mm_d=ks_cm_d*10,theta_fc=theta(100),theta_wp=theta(15000),source_id='soil_carsel',status='texture_class_reference',fc_wp_status='derived_from_VG_at_100cm_and_15000cm;head_selection_assumption'))

PLANTS=[
 dict(key='lettuce',name_zh='生菜',group='vegetable',root_range_m=[.3,.5]),
 dict(key='spinach',name_zh='菠菜',group='vegetable',root_range_m=[.3,.5]),
 dict(key='cabbage',name_zh='甘蓝',group='vegetable',root_range_m=[.5,.8]),
 dict(key='tomato',name_zh='番茄',group='vegetable',root_range_m=[.7,1.5]),
 dict(key='turf_grass',name_zh='草坪草',group='green_vegetation',root_range_m=[.5,1.0]),
 dict(key='conifer',name_zh='针叶绿植',group='green_vegetation',root_range_m=[1.0,1.5]),
]
for plant in PLANTS:
 plant.update(source_id='fao_root',root_status='FAO56_reference_range_not_province_measurement',physiology_status='generic_process_model_not_species_calibrated')
