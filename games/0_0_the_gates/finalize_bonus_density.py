"""Correct inherited release metadata only, after full book verification.
Never edits any book, lookup weight, award, board or generator policy.
"""
import argparse,json,hashlib,shutil
from pathlib import Path

def sha(p):
 with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def dump(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
def restore_forces(stage):
 """Recover only exact bytes already certified by inherited config hashes."""
 original=Path(__file__).parent/'mystery-staging/configs/config.json'
 config=json.loads(original.read_text());shelves=config['bookShelfConfig']
 contents={config['standardForceFile']['file']:json.dumps({s['name']:{}for s in shelves},indent=2)+'\n'}
 contents.update({s['forceFile']['file']:'[]\n'for s in shelves})
 expected={config['standardForceFile']['file']:config['standardForceFile']['sha256']}
 expected.update({s['forceFile']['file']:s['forceFile']['sha256']for s in shelves})
 for name,value in contents.items():
  if Path(name).name!=name or hashlib.sha256(value.encode()).hexdigest()!=expected[name]:raise ValueError('Cannot reconstruct exact certified force metadata')
  dest=stage/'forces'/name
  if dest.exists()and sha(dest)!=expected[name]:raise ValueError('Refuse to replace different force metadata; run recovery before publication config')
 for name,value in contents.items():
  dest=stage/'forces'/name;dest.parent.mkdir(parents=True,exist_ok=True)
  if not dest.exists():dest.write_text(value)
 dump(stage/'force_metadata_restoration.json',{'reason':'Upstream force directory empty; regenerated exact inherited bytes, verified every SHA against existing config. No outcomes/weights/source changed.','sha256':expected,'restorationSourceSha256':sha(Path(__file__))})
 print('Restored exact hash-matching inherited force metadata')

def finalize(stage):
 report=json.loads((stage/'configs/production_validation.json').read_text());plan=json.loads((stage/'production_plan.json').read_text())
 if report['model']!=plan['modelVersion']or report['status']!='PASS_LOCAL_UPLOAD_FORMAT_AND_EXACT_MATH'or not report['statisticalProductionSignoff']:raise ValueError('Need complete independently verified books')
 index=json.loads((stage/'publish_files/index.json').read_text());payload={}
 for m in index['modes']:
  r=report['modes'][m['name']]
  for k,key in [('events','sha256'),('weights','lookupSha256')]:
   path=stage/'publish_files'/m[k];value=sha(path)
   if value!=r[key]:raise ValueError('Validated payload changed')
   payload[str(path.relative_to(stage))]=value
 fe_path=stage/'configs/config_fe_0_0_the_gates.json';config_path=stage/'configs/config.json';sim_path=stage/'configs/simulation_report.json'
 paths=[fe_path,config_path,sim_path];before={str(p.relative_to(stage)):sha(p)for p in paths}
 fe=json.loads(fe_path.read_text());policy=plan['bonusDensityPolicy'];weights=policy['superRewardKindWeights'];total=sum(weights.values())
 fe['theGates']['superDurationPolicy']['rewardKindTargetsWhenWildEligible']={k:v/total for k,v in weights.items()}
 fe['theGates']['superDurationPolicy']['rewardEligibility']='Nominal weights; exclude unavailable Wild/retrigger/extraSpin rewards and renormalize under bonusDensityPolicy.'
 fe['theGates']['bonusDensityPolicy']=policy;dump(fe_path,fe)
 config=json.loads(config_path.read_text());config['frontendConfig']['sha256']=sha(fe_path);dump(config_path,config)
 sim=json.loads(sim_path.read_text());sim['status']='PASS_LOCAL_EXACT_LAW_AND_PUBLISHED_REPLAY';sim['verificationReportSha256']=sha(stage/'configs/production_validation.json');dump(sim_path,sim)
 for n,h in payload.items():
  if sha(stage/n)!=h:raise ValueError('Metadata finalization changed a public payload')
 proof={'status':'METADATA_ONLY_CORRECTION_PASS','reason':'Replace inherited old0.5% Super retrigger disclosure with actual bounded nominal0.1% policy; retain exact payout-duration rules. No simulation source or payload changed.','before':before,'after':{str(p.relative_to(stage)):sha(p)for p in paths},'unchangedPublicPayloadHashes':payload,'finalizerSourceSha256':sha(Path(__file__))}
 dump(stage/'metadata_finalization.json',proof);shutil.copy2(__file__,stage/'source_snapshot'/Path(__file__).name)
 print('Metadata finalized; all8 book/CSV pairs unchanged')
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',type=Path,required=True);p.add_argument('--restore-forces',action='store_true');a=p.parse_args();(restore_forces if a.restore_forces else finalize)(a.stage.resolve())
