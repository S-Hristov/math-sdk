"""Rebuild all six shared routes under approved Super duration economics.

Inputs are an explicitly selected v13/v14 shared-pool package. No live outcomes
are changed. Unsafe Super paths are omitted consistently from every route;
retained events/payouts and private plan IDs are preserved, public IDs remapped.
"""
import argparse
from fractions import Fraction as F
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from super_duration import (allowed,verify,install_fitter_policy,POLICY_VERSION,
                            REWARD_KIND_TARGETS)


def sha(path):
 h=hashlib.sha256()
 with path.open('rb')as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()


EXTENSION_FILES=('super_duration.py','build_super_duration.py','validate_super_duration.py','test_super_duration.py','mystery_extreme.py','build_mystery_extreme.py','test_mystery_extreme.py')


def capture_extensions(folder):
 return {name:(folder/name).read_bytes()for name in EXTENSION_FILES if (folder/name).is_file()}


def build(base,output):
 if output.exists():raise ValueError('Output exists; accepted libraries and earlier candidates are never replaced implicitly')
 source=base/'source_snapshot'
 engine_bytes={p.name:p.read_bytes()for p in source.glob('*.py')}
 own_bytes=capture_extensions(Path(__file__).parent)
 if 'max_win_policy.py'not in engine_bytes:raise ValueError('Verified shared-pool v13/v14 package required')
 sys.path.insert(0,str(source))
 import run as engine
 import reward_contract
 from artifacts import summarize_book,dump_json,mode_report,write_configs
 from book_storage import jsonl_reader,jsonl_writer,pool_path
 from validate_gates_artifacts import validate_book
 from validate_shared_plans import inputs
 from math_targets import TIERS,MODE_COSTS,MODE_GROUP_WEIGHTS,LOOKUP_SCALE,TARGET_RTP
 install_fitter_policy()
 groups=('zero','base','feature',*TIERS)
 pools={g:json.loads((base/f'pools/{g}.metadata.json').read_text())for g in groups}
 fp={t:json.loads((base/f'feature_tiers/pools/{t}.metadata.json').read_text())for t in TIERS}
 if any(len(pools[t])!=len(fp[t])for t in TIERS):raise ValueError('Shared plan support mismatch')
 keep=set()
 for a,b in zip(pools['super'],fp['super']):
  if a['poolId']!=b['poolId']:raise ValueError('Canonical/Feature Super ID mismatch')
  if allowed(a)and allowed(b):keep.add(a['poolId'])
 if not keep:raise ValueError('No safe Super support')
 output.mkdir(parents=True)
 for d in ['configs','publish_files','lookup_tables']:(output/d).mkdir()
 original_hashes={}
 print(f'Super retained {len(keep)}/{len(pools["super"])} paths; fully checking private pools...',flush=True)
 def copy_pool(group,is_feature=False):
  parent=base/'feature_tiers'if is_feature else base
  dest=output/'feature_tiers'if is_feature else output
  path=pool_path(parent,group);original_hashes[str(path.relative_to(base))]=sha(path)
  records=fp[group]if is_feature else pools[group]
  retained=[];mapping=[]
  with jsonl_reader(path)as stream,jsonl_writer(dest/f'pools/{group}.jsonl.zst')as out:
   count=0
   for line in stream:
    if count>=len(records):raise ValueError('Extra private candidate')
    book=json.loads(line);r=records[count];count+=1
    validate_book(book)
    actual=summarize_book(book)
    if actual!=r:raise ValueError(f'Private metadata mismatch {group}/{r["poolId"]}')
    if group=='super'and r['poolId']not in keep:continue
    out.write(line if line.endswith('\n')else line+'\n');retained.append(r);mapping.append(r['poolId'])
   if count!=len(records):raise ValueError('Missing private candidates')
  dump_json(dest/f'pools/{group}.metadata.json',retained)
  print(('FEATURE/'if is_feature else '')+group+f': verified {count}, retained {len(retained)}',flush=True)
  return retained,mapping
 pool_ids={}
 for g in groups:pools[g],pool_ids[g]=copy_pool(g)
 for t in TIERS:fp[t],_=copy_pool(t,True)
 fp['feature']=pools['feature']
 (output/'feature_tiers/pools').mkdir(exist_ok=True)
 os.link(output/'pools/feature.jsonl.zst',output/'feature_tiers/pools/feature.jsonl.zst')
 # Full private RNG-plan equivalence, not a metadata-only assertion.
 shared={}
 for tier in TIERS:
  from itertools import zip_longest
  n=0
  with jsonl_reader(output/f'pools/{tier}.jsonl.zst')as a,jsonl_reader(output/f'feature_tiers/pools/{tier}.jsonl.zst')as b:
   for aa,bb in zip_longest(a,b):
    if aa is None or bb is None:raise ValueError('Plan count mismatch')
    x,y=json.loads(aa),json.loads(bb);original,variant=inputs(x),inputs(y)
    if variant!=original[:len(variant)]:raise ValueError('Feature RNG plan changed')
    if x['payoutMultiplier']<2500000 and variant!=original:raise ValueError('Uncapped plan truncated')
    if x['poolId']!=y['poolId']or y['generation']['sharedBonusId']!=x['poolId']:raise ValueError('Plan identity mismatch')
    n+=1
  shared[tier]={'plans':n,'retainedOriginalPoolIds':pool_ids[tier],'allFeatureRngInputsMatch':True}
 print('Fitting all six routes with Super-only reward odds revision...',flush=True)
 weights,fits=engine.fit_shared(pools,fp)
 equality=engine.equality_report(pools,fp,weights)
 duration={}
 for mode,groups_ in MODE_GROUP_WEIGHTS.items():
  rows=[(r,w)for g in groups_ for r,w in zip((fp if mode=='FEATURE'else pools)[g],weights[mode][g])]
  duration[mode]=verify(rows,mode)
 reports={}
 for mode in MODE_COSTS:
  reports[mode]=engine.publish(output,mode,fp if mode=='FEATURE'else pools,weights,output/'feature_tiers'if mode=='FEATURE'else output)
 info={'gameId':'0_0_the_gates','modelVersion':engine.MODEL_VERSION,'samplingScheme':'shared-bonus-plans-v14',
       'samplesPerPool':None,'variablePoolCounts':{g:len(r)for g,r in pools.items()},'seed':20261031,
       'booksPerModeByMode':{m:r['books']for m,r in reports.items()},'status':'LOCAL_CANDIDATE_NOT_PRODUCTION_APPROVED',
       'superDurationPolicy':POLICY_VERSION,'sourceSnapshot':'source_snapshot','sourcePackage':str(base),
       'retainedEventPayoutsChanged':False,'publicBookIds':'reindexed contiguously; retained private plan IDs preserved'}
 write_configs(output,reports,info)
 fe_path=output/'configs/config_fe_0_0_the_gates.json';fe=json.loads(fe_path.read_text())
 fe['theGates']['superDurationPolicy']={'version':POLICY_VERSION,'longSpins':30,'minimumBonusPayoutX':500,'maxConditionalProbability':.01,'mediumSpins':20,'recoupBonusPayoutX':300,'minimumConditionalRecoupProbability':.8,'rewardKindTargetsWhenWildEligible':{k:float(v)for k,v in REWARD_KIND_TARGETS.items()}}
 dump_json(fe_path,fe)
 config_path=output/'configs/config.json';config=json.loads(config_path.read_text());config['frontendConfig']['sha256']=sha(fe_path);dump_json(config_path,config)
 dump_json(output/'configs/weighting_report.json',fits)
 dump_json(output/'configs/shared_bonus_validation.json',{'privateReplay':shared,'conditionalSelection':equality})
 proof={'status':'PASS','policy':POLICY_VERSION,'routes':duration,'retainedSuperPlans':len(keep),'removedUnsafeSuperPlans':len(pool_ids.get('super',[])),
        'rewardOddsRevision':{'oldEligibleRetrigger':.05,'newEligibleRetrigger':.005,'additiveRedistribution':.445,'reason':'Original reward odds were infeasible with approved <=1% long-bonus cap; no awarded spins truncated'},
        'reports':reports,'sourcePackage':str(base),'payoutScope':'bonus only; entry awards do not satisfy thresholds'}
 proof['removedUnsafeSuperPlans']=len(json.loads((base/'pools/super.metadata.json').read_text()))-len(keep)
 dump_json(output/'configs/super_duration_validation.json',proof)
 dump_json(output/'configs/super_duration_generation.json',{'policy':POLICY_VERSION,'sourcePackage':str(base),'sourcePoolHashes':original_hashes,
     'engineSourceHashes':{n:hashlib.sha256(b).hexdigest()for n,b in engine_bytes.items()},'builderSourceHashes':{n:hashlib.sha256(b).hexdigest()for n,b in own_bytes.items()},'filteredPoolIds':pool_ids,'productionApproval':False})
 snap=output/'source_snapshot';snap.mkdir()
 for name,data in {**engine_bytes,**own_bytes}.items():(snap/name).write_bytes(data)
 for path,h in original_hashes.items():
  if sha(base/path)!=h:raise ValueError('Input package changed during rebuild')
 for name,data in engine_bytes.items():
  if (source/name).read_bytes()!=data:raise ValueError('Input engine source changed during rebuild')
 print(json.dumps({'status':'PASS_LOCAL_CANDIDATE','counts':info['booksPerModeByMode'],'duration':duration},indent=2),flush=True)
 return proof

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base-library',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();build(a.base_library.resolve(),a.output.resolve())
