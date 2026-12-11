"""Add genuinely generated/replayed premium-diverse plans to the 100k-min support.
Old accepted libraries/packages remain unchanged. Preserve all max/1000 anchors.
No cosmetic relabeling, payout edits, support cloning or live outcome steering.
"""
import argparse,concurrent.futures as futures,gc,hashlib,io,json,multiprocessing as mp,os,shutil,sys
from pathlib import Path
import zstandard as zstd
from production_finish import sha,dump,frames,verify_prepared
from symbol_proposal import VERSION
from symbol_participation import symbol_metrics
SEED=20261211
COUNT=5000
ENGINE=None;STAGE=None

def initialize(stage):
 global ENGINE,STAGE
 STAGE=Path(stage);sys.path.insert(0,str(STAGE/'generation_source'))
 from symbol_proposal import install
 install()
 import run
 ENGINE=run

def chunk(job):
 group,start,count=job;folder=STAGE/'fresh_symbol_plans'/group;folder.mkdir(parents=True,exist_ok=True)
 key=f'{start:07d}';done=folder/(key+'.done.json')
 if done.exists():
  p=json.loads(done.read_text())
  if p['policy']!=VERSION or p['seed']!=SEED or p['count']!=count:raise ValueError('Generation resume changed')
  for name,h in p['hashes'].items():
   if sha(folder/name)!=h:raise ValueError('Generated chunk changed')
  return str(done)
 from super_duration import allowed
 from gates_math import seed_for
 metadata=[];seen=set();paths=[folder/(key+'.jsonl.zst'),folder/(key+'.feature.jsonl.zst')]
 with paths[0].open('wb') as a,paths[1].open('wb') as b,zstd.ZstdCompressor(level=6).stream_writer(a) as out,zstd.ZstdCompressor(level=6).stream_writer(b) as fout:
  for i in range(start,start+count):
   identifier=9_000_000_000_000+i
   for attempt in range(1000):
    book=ENGINE.candidate((group,identifier,seed_for(SEED,VERSION,attempt)))
    meta=ENGINE.summarize_book(book)
    if not allowed(meta) or meta['has1000Reward'] or meta['payoutMultiplier']==2500000:continue
    variant=ENGINE.feature_variant(book,group,identifier,SEED);ENGINE.validate_book(variant)
    vm=ENGINE.summarize_book(variant)
    if not allowed(vm):continue
    if max(len(ENGINE.sdk_book_json(x).encode()) for x in (book,variant))>(1<<20)-4096:continue
    digest=book['generation']['sharedPlanDigest']
    if digest in seen:raise ValueError('Duplicate generated RNG plan')
    seen.add(digest)
    for value,target in ((book,out),(variant,fout)):
     value['generation']['symbolProposalVersion']=VERSION
     value['generation']['symbolProposalSeed']=SEED
     value['generation']['symbolProposalAttempt']=attempt
     target.write((json.dumps(value,separators=(',',':'))+'\n').encode())
    meta=ENGINE.summarize_book(book);vm=ENGINE.summarize_book(variant)
    meta['symbolMetrics']=symbol_metrics(book['events']);vm['symbolMetrics']=symbol_metrics(variant['events'])
    metadata.append({'canonical':meta,'feature':vm});break
   else:raise RuntimeError('No legal safe diverse plan: '+str((group,i)))
 mpth=folder/(key+'.metadata.json');mpth.write_text(json.dumps(metadata,separators=(',',':'))+'\n')
 dump(done,{'group':group,'start':start,'count':count,'seed':SEED,'policy':VERSION,'hashes':{p.name:sha(p) for p in paths+[mpth]},'allCanonicalAndFeatureMathematicallyReplayed':True})
 print('GENERATED',group,start+count,flush=True);return str(done)

def replacements(records,count):
 eligible=[i for i,r in enumerate(records) if r['payoutMultiplier']!=2500000 and not r['has1000Reward'] and i>=4]
 if len(eligible)<count:raise ValueError('Insufficient replaceable ordinary support')
 # Offline support selection only. Live frequency still fitted/independently validated.
 def key(i):
  m=records[i]['symbolMetrics'];ratio=m['premiumClusters']/max(1,m['clusters'])
  digest=records[i]['generation']['sharedPlanDigest']
  return ratio,hashlib.sha256(f'{SEED}:{digest}'.encode()).digest()
 return set(sorted(eligible,key=key)[:count])

def merge(stage,group):
 completed=stage/'support_refresh'/f'{group}.json'
 if completed.exists():
  cp=json.loads(completed.read_text())
  for rel,h in cp['hashes'].items():
   if sha(stage/rel)!=h:raise ValueError('Merged support changed')
  return
 pending=stage/'support_refresh'/f'{group}.pending.json'
 if pending.exists():raise ValueError('Interrupted merge; restore this candidate group from its verified original before retrying')
 canonical=stage/f'pools/{group}.metadata.json';records=json.loads(canonical.read_text());chosen=replacements(records,COUNT)
 chunks=sorted((stage/'fresh_symbol_plans'/group).glob('*.done.json'));proofs=[json.loads(p.read_text()) for p in chunks]
 if sum(p['count'] for p in proofs)!=COUNT:raise ValueError('Incomplete fresh generation')
 fresh=[]
 for done,proof in zip(chunks,proofs):
  for name,h in proof['hashes'].items():
   if sha(done.parent/name)!=h:raise ValueError('Fresh plans changed')
  fresh.extend(json.loads(done.with_name(done.name.replace('.done.json','.metadata.json')).read_text()))
 kept={r['generation']['sharedPlanDigest'] for i,r in enumerate(records) if i not in chosen}
 new=[v['canonical']['generation']['sharedPlanDigest'] for v in fresh]
 if len(new)!=len(set(new)) or kept.intersection(new):raise ValueError('Duplicate canonical plans')
 if len(kept)+len(new)!=len(records):raise ValueError('Original support was not unique')
 dump(pending,{'group':group,'replacedIndices':sorted(chosen),'sourceCheckpointSha256':sha(stage/f'checkpoints/{group}.json'),'status':'MERGE_IN_PROGRESS_NOT_PUBLISHABLE'})
 oldhashes={};newhashes={}
 for feature in (False,True):
  base=stage/'feature_tiers' if feature else stage;book=base/f'pools/{group}.jsonl.zst';meta=base/f'pools/{group}.metadata.json';key='feature' if feature else 'canonical'
  ms=json.loads(meta.read_text());oldhashes[str(book.relative_to(stage))]=sha(book);oldhashes[str(meta.relative_to(stage))]=sha(meta)
  def fresh_lines():
   for done in chunks:
    suffix='.feature.jsonl.zst' if feature else '.jsonl.zst'
    yield from frames(done.with_name(done.name.replace('.done.json',suffix)))
  generated=iter(fresh_lines());j=0;temporary=book.with_suffix('.refresh.tmp')
  with temporary.open('wb') as raw,zstd.ZstdCompressor(level=6).stream_writer(raw) as out:
   for i,line in enumerate(frames(book)):
    if i in chosen:line=next(generated);ms[i]=fresh[j][key];j+=1
    out.write(line.encode())
  if i+1!=len(ms) or j!=COUNT or next(generated,None) is not None:raise ValueError('Merged count mismatch')
  os.replace(temporary,book);meta.write_text(json.dumps(ms,separators=(',',':'))+'\n')
  newhashes[str(book.relative_to(stage))]=sha(book);newhashes[str(meta.relative_to(stage))]=sha(meta)
  del ms;gc.collect()
 cp_path=stage/f'checkpoints/{group}.json';cp=json.loads(cp_path.read_text())
 cp.update(booksSha256=newhashes[f'pools/{group}.jsonl.zst'],metadataSha256=newhashes[f'pools/{group}.metadata.json'],featureBooksSha256=newhashes[f'feature_tiers/pools/{group}.jsonl.zst'],featureMetadataSha256=newhashes[f'feature_tiers/pools/{group}.metadata.json'])
 dump(cp_path,cp);dump(completed,{'freshPlans':COUNT,'originalRecords':len(records),'replacedIndices':sorted(chosen),'originalHashes':oldhashes,'hashes':newhashes,'uniqueSharedPlans':len(kept)+len(new),'allOriginalMaxAnd1000RewardAnchorsRetained':True,'freshChunks':{str(p.relative_to(stage)):sha(p) for p in chunks}})
 pending.unlink()
 print('MERGED',group,len(records),COUNT,flush=True)

def run(stage,workers=4):
 if (stage/'fit_complete.json').exists() or any((stage/'fit_cache').glob('*.json')):raise ValueError('Do not change already fitted support')
 before=stage/'inputs/reweight-only-infeasible.json'
 if not before.exists():
  verify_prepared(stage)
  dump(before,{'previousPlan':json.loads((stage/'production_plan.json').read_text()),'previousPhaseManifest':json.loads((stage/'production_phase_manifest.json').read_text()),'reason':'Full probability box LP infeasible with approved symbol and all old constraints; fresh legal outcomes required. No relaxed constraints.','failedFitLogSha256':sha(Path('/private/tmp/gates-symbol-fit.log'))})
  shutil.copyfile('/private/tmp/gates-symbol-fit.log',stage/'inputs/reweight-only-infeasible.log')
 if not(stage/'generation_source').exists():
  shutil.copytree(stage/'source_snapshot',stage/'generation_source')
  for name in ['symbol_proposal.py','production_symbol_support.py']:
   shutil.copyfile(Path(__file__).parent/name,stage/'generation_source'/name)
 jobs=[(g,i,min(100,COUNT-i)) for g in ('normal','super','hidden') for i in range(0,COUNT,100)]
 with futures.ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('spawn'),initializer=initialize,initargs=(str(stage),)) as pool:
  # Keep the submission window bounded: completed jobs return tiny paths only.
  for result in pool.map(chunk,jobs,chunksize=1):pass
 for group in ('normal','super','hidden'):
  if shutil.disk_usage(stage).free<3*1024**3:raise RuntimeError('3GiB merge reserve reached; generated chunks safely retained')
  merge(stage,group)
 for name in ['symbol_proposal.py','production_symbol_support.py','symbol_participation.py','production_finish.py','production_verify.py','production_export.py','production_symbol_reweight.py','test_symbol_participation.py','test_symbol_proposal.py']:
  shutil.copyfile(Path(__file__).parent/name,stage/'source_snapshot'/name)
 plan=json.loads((stage/'production_plan.json').read_text());plan.update(modelVersion='the-gates-100k-symbol-support-20261211',symbolProposal={'version':VERSION,'seed':SEED,'freshCanonicalPlansPerTier':COUNT,'allFreshPlansAndFeatureEntriesFullyReplayed':True},status='PREPARED_FRESH_LEGAL_SYMBOL_SUPPORT_PENDING_FIT')
 dump(stage/'production_plan.json',plan)
 phase=json.loads((stage/'production_phase_manifest.json').read_text());phase['priorReweightOnlyAttemptSha256']=sha(before);phase['sourceHashes']={str(p.relative_to(stage)):sha(p) for p in (stage/'source_snapshot').iterdir() if p.is_file()};phase['generationSourceHashes']={str(p.relative_to(stage)):sha(p) for p in (stage/'generation_source').iterdir() if p.is_file()};phase['status']='FROZEN_FRESH_SYMBOL_SUPPORT';dump(stage/'production_phase_manifest.json',phase)
 prepared=json.loads((stage/'prepared.json').read_text());prepared['status']='FRESH_SYMBOL_SUPPORT_PREPARED';prepared['supportRefreshProofs']={g:sha(stage/f'support_refresh/{g}.json') for g in ('normal','super','hidden')};prepared['checkpoints']={g:json.loads((stage/f'checkpoints/{g}.json').read_text()) for g in plan['poolCounts']};dump(stage/'prepared.json',prepared)
 verify_prepared(stage)

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',type=Path,required=True);p.add_argument('--workers',type=int,default=4);a=p.parse_args();run(a.stage.resolve(),a.workers)
