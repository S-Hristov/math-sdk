"""One predeclared long finite-LUT test; keep the initial20M evidence.
20B/mode chosen once from the worst measured theoretical standard deviation:
BASE's sigma~38.45 gives95% CI half-width~0.000533 at20B, well inside0.002.
No repeat-until-pass, outcome edits or seed shopping. Not fresh gameplay RNG.
"""
import argparse,csv,hashlib,json,math
from fractions import Fraction as F
from pathlib import Path
import numpy as np
from production_finish import COSTS,sha,dump

def run(stage,draws=20000000000,seed=20261126):
 original=json.loads((stage/'configs/production_validation.json').read_text())
 if original['status']!='PASS_LOCAL_UPLOAD_FORMAT_AND_EXACT_MATH':raise ValueError('Requires complete production scan')
 rng=np.random.default_rng(seed);result={'status':'PENDING','drawsPerMode':draws,'totalDraws':draws*7,'seed':seed,'method':'Seeded multinomial counts of actual published finite-LUT IID selections; not independent fresh gameplay generation','planning':'Single20B/mode run predeclared from theoretical worst-mode variance; same seed as initial20M, no retries/seed shopping','codeSha256':sha(Path(__file__)),'modes':{}}
 for name,cost in COSTS.items():
  path=stage/f'publish_files/lookUpTable_{name}_0.csv';reference=original['modes'][name]
  if sha(path)!=reference['lookupSha256']:raise ValueError('Published lookup changed')
  weights=[];payouts=[]
  with path.open()as f:
   for j,row in enumerate(csv.reader(f)):
    i,w,p=map(int,row)
    if i!=j or w<=0:raise ValueError('Invalid lookup')
    weights.append(w);payouts.append(p)
  total=sum(weights);exact=F(sum(w*p for w,p in zip(weights,payouts)),100*total*cost)
  if str(exact)!=reference['exactRtp']:raise ValueError('Exact finite law changed')
  probability=np.asarray(weights,dtype=np.float64)/total;values=np.asarray(payouts,dtype=np.float64)/(100*cost)
  counts=rng.multinomial(draws,probability)
  if int(counts.sum())!=draws:raise ValueError('Draw count overflow/mismatch')
  sample=float(counts@values/draws);theory=float(exact);se=math.sqrt(float(probability@((values-theory)**2))/draws);ci=[sample-1.96*se,sample+1.96*se];passed=ci[0]>=.959 and ci[1]<=.963
  result['modes'][name]={'lookupSha256':reference['lookupSha256'],'records':len(weights),'exactRtp':str(exact),'simulation':{'draws':draws,'sampleRtp':sample,'standardError':se,'approx95Interval':ci,'tolerance':.002,'statisticalConvergencePassed':passed,'zVsExact':(sample-theory)/se if se else 0}}
  print(name,json.dumps(result['modes'][name]),flush=True)
 result['status']='PASS_FINITE_LUT_STATISTICAL_CONVERGENCE'if all(v['simulation']['statisticalConvergencePassed']for v in result['modes'].values())else'FAIL_FINITE_LUT_STATISTICAL_CONVERGENCE'
 dump(stage/'configs/production_long_sampling.json',result)
 return result
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',type=Path,required=True);p.add_argument('--draws',type=int,default=20000000000);p.add_argument('--seed',type=int,default=20261126);a=p.parse_args();r=run(a.stage.resolve(),a.draws,a.seed)
 if r['status']!='PASS_FINITE_LUT_STATISTICAL_CONVERGENCE':raise SystemExit(1)
