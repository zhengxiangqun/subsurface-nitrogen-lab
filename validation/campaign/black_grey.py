"""Literature-reported stream quality; missing province/stream combinations stay absent."""
import json,itertools,copy
from run_campaign import ROOT,run_one
from reference_data import SITES,SOILS,PLANTS,WASTEWATER
SOURCE='https://zlxb.zafu.edu.cn/article/doi/10.11833/j.issn.2095-0756.20260114'
# Numeric facts transcribed from Table 1 of Chen et al. (2026), not original individual samples.
RECORDS=[
 dict(region='JX',stream='black',cod=626.5,nh=112.6,tn=183.6,original_doi='10.11870/cjlyzyyhj202403014'),
 dict(region='JX',stream='grey',cod=487.5,nh=19.4,tn=33.9,original_doi='10.11870/cjlyzyyhj202403014'),
 dict(region='HB',stream='black',cod=1042.,nh=97.4,tn=158.4,original_doi='10.3969/j.issn.1673-1212.2024.01.008'),
 dict(region='HB',stream='grey',cod=549.,nh=6.,tn=21.2,original_doi='10.3969/j.issn.1673-1212.2024.01.008'),
 dict(region='JS',stream='black',cod=957.,nh=123.,tn=411.3,original_doi='10.3969/j.issn.1001-0505.2022.03.020'),
 dict(region='ZJ',stream='black',cod=1042.5,nh=None,tn=187.5,original_doi='10.15985/j.cnki.1001-3865.2017.10.017'),
 dict(region='SC',stream='grey',cod=135.,nh=7.2,tn=8.7,original_doi='10.13205/j.hjgc.201808033'),
 dict(region='SD',stream='grey',cod=504.4,nh=3.1,tn=14.5,original_doi=None),
]
def main():
 metadata=dict(source=SOURCE,location='Table 1',units='mg/L',grade='review_table_reported_values_not_provincial_mean_or_original_sample_database',original_articles_full_text_verified=False,records=RECORDS)
 (ROOT/'data/black_grey_reported.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
 folder=ROOT/'results/black_grey_pairs'
 if folder.exists():raise SystemExit('Do not overwrite a prior run')
 folder.mkdir();results=[];cases=[]
 for region,soil,plant,load,share in itertools.product(('JX','HB'),SOILS,PLANTS,(10,20,40),(.1,.2,.4)):
  site=next(s for s in SITES if s['code']==region)
  black=next(r for r in RECORDS if r['region']==region and r['stream']=='black');grey=next(r for r in RECORDS if r['region']==region and r['stream']=='grey')
  tn=share*black['tn']+(1-share)*grey['tn'];cod=share*black['cod']+(1-share)*grey['cod']
  case=dict(case_id=f'paired-{region}-{soil["key"]}-{plant["key"]}-L{load}-B{share}',site=site,soil=soil,plant=plant,load=load,tn=tn,
            forcing_overrides=dict(tn_mg_l=tn,cod_mg_l=cod),parameter_overrides=dict(p_black_q_share=share,p_black_n_share=share*black['tn']/tn,p_black_cod_share=share*black['cod']/cod,p_black_org_frac=1-black['nh']/black['tn'],p_grey_org_frac=1-grey['nh']/grey['tn']))
  cases.append(case);result=run_one(case);results.append(result)
  if len(results)%50==0:print('paired cases',len(results),flush=True)
 (folder/'cases.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding='utf-8')
 (folder/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
 (folder/'summary.json').write_text(json.dumps(dict(total=len(results),passed=sum(r['passed'] for r in results),failed=sum(not r['passed'] for r in results),function_calls=sum(r.get('total_function_calls',0) for r in results),all_passed=all(r['passed'] for r in results),scope='Two provinces with paired streams; assumed flow shares .1/.2/.4; no nitrate data, so TN-NH4 treated as organic N by declared approximation; unpaired records not synthesized into pairs',empirical_validation=False),indent=2),encoding='utf-8')
if __name__=='__main__':main()
