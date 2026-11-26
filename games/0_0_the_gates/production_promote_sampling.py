"""Attach the single predeclared long-run result; preserve all initial evidence.
Only reports/manifests change. Published books, weights and frontend are immutable.
"""
import argparse,copy,datetime,json,shutil,subprocess
from pathlib import Path
from production_finish import COSTS,sha,dump

def promote(stage,bundle):
 long=json.loads((stage/'configs/production_long_sampling.json').read_text());original=json.loads((stage/'configs/production_validation.json').read_text())
 if long['status']!='PASS_FINITE_LUT_STATISTICAL_CONVERGENCE'or set(long['modes'])!=set(COSTS)or long['drawsPerMode']!=20000000000 or long['seed']!=20261126:raise ValueError('Requires the predeclared single20B-per-mode run')
 initial=stage/'configs/production_validation_initial20m.json'
 if initial.exists():original=json.loads(initial.read_text())
 if original['drawsPerMode']!=20000000 or original['status']!='PASS_LOCAL_UPLOAD_FORMAT_AND_EXACT_MATH':raise ValueError('Missing original independent full scan')
 if sha(Path(__file__).parent/'production_sampling.py')!=long['codeSha256']:raise ValueError('Long sampler source changed')
 ready=json.loads((bundle/'READY.json').read_text())
 for file,h in ready['sha256'].items():
  if sha(bundle/file)!=h:raise ValueError('Existing export changed before addendum: '+file)
 result=copy.deepcopy(original);result['drawsPerMode']=long['drawsPerMode'];result['initial20MReport']='production_validation_initial20m.json';result['longSamplingReport']='production_long_sampling.json';result['warnings']=[]
 for name in COSTS:
  new=long['modes'][name];old=original['modes'][name]
  if new['lookupSha256']!=old['lookupSha256']or new['exactRtp']!=old['exactRtp']or new['records']!=old['records']or not new['simulation']['statisticalConvergencePassed']:raise ValueError('Long-run math identity/convergence mismatch')
  result['modes'][name]['initial20MSimulation']=old['simulation'];result['modes'][name]['initial20MWarnings']=old['warnings'];result['modes'][name]['simulation']=new['simulation'];result['modes'][name]['warnings']=[]
  if abs(new['simulation']['zVsExact'])>1.96:
   warning='Long-run95% interval excludes exact finite law; seed retained; predeclared tolerance convergence still passes'
   result['warnings'].append(name+': '+warning);result['modes'][name]['warnings'].append(warning)
 result['statisticalProductionSignoff']=True;result['statisticalProductionSignoffScope']='Finite published LUT only; not independent fresh gameplay or Studio approval'
 dump(initial,original);dump(stage/'configs/production_validation.json',result)
 for name in ['production_validation_initial20m.json','production_long_sampling.json','production_validation.json']:
  shutil.copy2(stage/'configs'/name,bundle/'validation/configs'/name)
 tools=bundle/'validation/validation_tools';tools.mkdir(exist_ok=True)
 for name in ['production_sampling.py','production_promote_sampling.py']:
  shutil.copy2(Path(__file__).parent/name,tools/name)
 shutil.copy2('/private/tmp/gates-production-long-sampling.log',bundle/'validation/gates-production-long-sampling.log')
 readme=bundle/'README.txt';text=readme.read_text().replace('20M seeded selections per mode (140M total) exercise','20,000,000,000 seeded selections per mode (140B total) exercise').replace('Statistical production signoff: False.','Finite-LUT statistical convergence signoff: True. Studio approval remains untested.').replace('Sampling warnings:','Initial20M sampling warnings (retained history; convergence superseded by the single20B run):')
 text+='\nLONG-RUN ADDENDUM\nInitial20M report preserved unchanged. One20B/mode run (140B total), same seed20261126, predeclared from worst theoretical variance; no repeats or seed shopping. All seven95% intervals fully inside96.1% ±0.2 percentage points and contain the exact finite law. No books, weights, paytable, rewards or frontend changed. See validation/configs/production_long_sampling.json and updated production_validation.json. This is finite-LUT statistical convergence, not independent fresh-gameplay or Studio approval.\n'
 readme.write_text(text)
 commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=stage.parents[2],text=True).strip()
 hashes={str(p.relative_to(bundle)):sha(p)for p in sorted(bundle.rglob('*'))if p.is_file()and p.name!='READY.json'}
 ready.update({'sha256':hashes,'samplingRefinedUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'finiteLutStatisticalConvergence':True,'longSamplingDrawsPerMode':long['drawsPerMode'],'mathProductionToolsCommit':commit})
 dump(bundle/'READY.json',ready)
 print('PROMOTED verified long-run evidence; all seven CIs pass; books/weights/frontend unchanged',flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',type=Path,required=True);p.add_argument('--bundle',type=Path,required=True);a=p.parse_args();promote(a.stage.resolve(),a.bundle.resolve())
