"""Reweight verified, unchanged 100k-min books for approved symbol participation.
Preserve accepted source/public files. No fake symbol substitution or payout edits.
New metadata is independently counted from the bound original event streams.
"""
import argparse,concurrent.futures as futures,csv,gc,io,json,multiprocessing as mp,os,shutil
from pathlib import Path
from fractions import Fraction as F
import zstandard as zstd
from production_finish import sha,dump,verify_prepared,check_fit,COSTS,GROUPS,write_configs
from production_profile import minimum_records
from symbol_participation import POLICY_VERSION,symbol_metrics

POLICY={'version':POLICY_VERSION,'premiumSymbols':['GUARDIAN_MASK','SUN_MEDALLION','SACRED_EYE','RUNE_CHALICE','CRYSTAL_ORB'],'minimumPremiumClusterShare':.25,'minimumPremiumBonusRate':.70,'minimumEachSymbolClusterShare':.02,'conditionalOn':'each actual bonus tier; count evaluated paid clusters only'}

def measure(job):
 source,stage,rel=map(Path,job);src=source/rel;dst=stage/rel;meta=src.with_name(src.name.replace('.jsonl.zst','.metadata.json'));out=dst.with_name(dst.name.replace('.jsonl.zst','.metadata.json'))
 checkpoint=stage/'symbol_measurements'/(str(rel).replace('/','_')+'.json')
 if checkpoint.exists():
  p=json.loads(checkpoint.read_text())
  if p['booksSha256']!=sha(src) or p['metadataSha256']!=sha(out):raise ValueError('Measured pool changed')
  return str(rel)
 records=json.loads(meta.read_text());n=0
 with src.open('rb') as raw,zstd.ZstdDecompressor().stream_reader(raw) as stream:
  for n,line in enumerate(io.TextIOWrapper(stream),1):
   b=json.loads(line);r=records[n-1]
   if b['poolId']!=r['poolId'] or b['payoutMultiplier']!=r['payoutMultiplier']:raise ValueError('Source book/metadata mismatch')
   r['symbolMetrics']=symbol_metrics(b['events'])
   if r['symbolMetrics'].get('tier')!=r.get('triggerTier'):raise ValueError('Bonus envelope mismatch')
   if n%10000==0:print('SYMBOL METRICS',rel,n,flush=True)
 if n!=len(records):raise ValueError('Source record count mismatch')
 dst.parent.mkdir(parents=True,exist_ok=True)
 if not dst.exists():os.link(src,dst)
 out.write_text(json.dumps(records,separators=(',',':'))+'\n')
 dump(checkpoint,{'records':n,'booksSha256':sha(src),'sourceMetadataSha256':sha(meta),'metadataSha256':sha(out),'method':'independent scan of every original evaluated free-spin cascadeWin'})
 return str(rel)

def prepare(source,stage,workers=3):
 if stage==source or stage.is_relative_to(source):raise ValueError('Separate canonical stage required')
 verify_prepared(source);check_fit(source)
 accepted=json.loads((source/'configs/production_validation.json').read_text())
 if accepted['status']!='PASS_LOCAL_UPLOAD_FORMAT_AND_EXACT_MATH':raise ValueError('Source has no production verification')
 stage.mkdir(parents=True,exist_ok=True)
 if shutil.disk_usage(stage).free<2*1024**3:raise RuntimeError('2GiB hard-link-only reserve reached')
 if not(stage/'source_snapshot').exists():
  shutil.copytree(source/'source_snapshot',stage/'source_snapshot',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
  for name in ['symbol_participation.py','production_symbol_reweight.py','test_symbol_participation.py','production_finish.py','production_verify.py','production_export.py']:
   shutil.copyfile(Path(__file__).parent/name,stage/'source_snapshot'/name)
 plan={**json.loads((source/'production_plan.json').read_text()),'source':str(source),'modelVersion':'the-gates-100k-symbol-participation-20261211','symbolParticipationPolicy':POLICY,'status':'REWEIGHTING_UNCHANGED_FULLY_REPLAYED_OUTCOMES'}
 minimum_records(plan)
 path=stage/'production_plan.json'
 if path.exists() and json.loads(path.read_text())!=plan:raise ValueError('Resume policy changed')
 dump(path,plan)
 jobs=[Path(f'pools/{g}.jsonl.zst') for g in GROUPS]+[Path(f'feature_tiers/pools/{g}.jsonl.zst') for g in ('normal','super','hidden')]
 with futures.ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('spawn')) as pool:
  for result in pool.map(measure,[(str(source),str(stage),str(p)) for p in jobs]):print('MEASURED',result,flush=True)
 proofs={}
 for g in GROUPS:
  old=json.loads((source/f'checkpoints/{g}.json').read_text());p={**old,'metadataSha256':sha(stage/f'pools/{g}.metadata.json')}
  if g in ('normal','super','hidden'):p['featureMetadataSha256']=sha(stage/f'feature_tiers/pools/{g}.metadata.json')
  dump(stage/f'checkpoints/{g}.json',p);proofs[g]=p
 for name in ('inputs','selection'):
  if (source/name).exists() and not(stage/name).exists():shutil.copytree(source/name,stage/name)
 manifest={'status':'FROZEN_REWEIGHT_SOURCES','sourceHashes':{str(p.relative_to(stage)):sha(p) for p in (stage/'source_snapshot').iterdir() if p.is_file()},'sourceOriginalPhaseManifestSha256':sha(source/'production_phase_manifest.json'),'sourceOriginalPreparedSha256':sha(source/'prepared.json'),'originalOutcomesFullyReplayed':True,'symbolMetricsIndependentlyRecounted':True}
 phase=stage/'production_phase_manifest.json'
 if phase.exists():
  previous=json.loads(phase.read_text())
  if previous['sourceHashes']!=manifest['sourceHashes']:raise ValueError('Frozen reweight sources changed')
 else:dump(phase,manifest)
 dump(stage/'prepared.json',{'status':'UNCHANGED_OUTCOMES_SYMBOL_METRICS_PREPARED','buildProfile':plan['buildProfile'],'poolCounts':plan['poolCounts'],'modeCounts':plan['modeCounts'],'checkpoints':proofs})


def publish_reused(source,stage):
 verify_prepared(stage);check_fit(stage)
 plan=json.loads((stage/'production_plan.json').read_text());reports=json.loads((stage/'fit_reports.json').read_text())
 if plan.get('symbolProposal'):raise ValueError('Fresh outcomes require ordinary full publication, not payload reuse')
 for rel in [Path(f'pools/{g}.jsonl.zst')for g in GROUPS]+[Path(f'feature_tiers/pools/{g}.jsonl.zst')for g in ('normal','super','hidden')]:
  if sha(stage/rel)!=sha(source/rel):raise ValueError('Payload reuse requires unchanged private outcomes: '+str(rel))
 from math_targets import MODE_GROUP_WEIGHTS
 for name in COSTS:
  original=json.loads((source/f'published/{name}.json').read_text());index=json.loads((source/'publish_files/index.json').read_text());m=next(m for m in index['modes'] if m['name']==name)
  book=source/'publish_files'/m['events']
  if sha(book)!=original['compressedSha256']:raise ValueError('Original public book changed')
  dest=stage/'publish_files'/m['events'];dest.parent.mkdir(exist_ok=True)
  if not dest.exists():os.link(book,dest)
  private=stage/'feature_tiers' if name=='FEATURE' else stage
  groups=['normal','super','hidden'] if name=='MYSTERY_EXTREME' else list(MODE_GROUP_WEIGHTS[name])
  total=moment=n=0;counts=[0,0,0,0];minimum=None
  lut=stage/'publish_files'/m['weights']
  with lut.open('w') as f, (source/'publish_files'/m['weights']).open() as old:
   oldrows=csv.reader(old)
   for g in groups:
    records=json.loads(((stage if g=='feature' else private)/f'pools/{g}.metadata.json').read_text());weights=json.loads((stage/f'weights/{name}.{g}.json').read_text())
    if len(records)!=len(weights):raise ValueError('New lookup shape mismatch')
    for r,w in zip(records,weights):
     previous=next(oldrows);p=r['payoutMultiplier']
     if int(previous[0])!=n or int(previous[2])!=p:raise ValueError('Reweight changed public payout order')
     f.write(f'{n},{w},{p}\n');n+=1;total+=w;moment+=p*w
     if r['triggerTier']=='super':
      spins=r['experience']['freeSpins'];counts[0]+=w
      if spins>=30:counts[1]+=w;minimum=r['freeGameWins'] if minimum is None else min(minimum,r['freeGameWins'])
      if spins>=20:
       counts[2]+=w
       if r['freeGameWins']>=300:counts[3]+=w
   if next(oldrows,None) is not None:raise ValueError('Truncated replacement lookup')
  exact=F(moment,100*total*COSTS[name])
  if n!=plan['modeCounts'][name] or abs(exact-F(961,1000))>F(1,100000000):raise ValueError('Reweight RTP/count mismatch')
  proof={**original,'lookupSha256':sha(lut),'superCounts':counts,'minimumLongBonusX':minimum,'exactRtp':str(exact),'weightRevision':POLICY_VERSION,'unchangedPayloadSource':str(book),'originalPublicationProofSha256':sha(source/f'published/{name}.json')}
  dump(stage/f'published/{name}.json',proof)
  print('REWEIGHT PUBLISHED',name,n,str(exact),flush=True)
 # Prior immutable per-chunk event proofs remain valid: scan_frame ignores old weight summaries.
 # New aggregate weights/payouts/Super counts are independently checked against each new CSV.
 if not(stage/'publication_chunks').exists():shutil.copytree(source/'publication_chunks',stage/'publication_chunks',copy_function=os.link)
 write_configs(stage,reports)

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('phase',choices=['prepare','publish']);p.add_argument('--source-stage',type=Path,required=True);p.add_argument('--stage',type=Path,required=True);p.add_argument('--workers',type=int,default=3);a=p.parse_args()
 if a.phase=='prepare':prepare(a.source_stage.resolve(),a.stage.resolve(),a.workers)
 else:
  from production_finish import initialize
  initialize(a.stage.resolve());publish_reused(a.source_stage.resolve(),a.stage.resolve())
