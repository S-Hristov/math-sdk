"""Correct Mystery Extreme/no-bonus and reel1/2 suspense entries.
Reuse five byte-identical verified modes and all evaluated bonus plans. Build,
replay, independently scan only changed payloads. Never overwrite prior releases.
"""
import argparse,concurrent.futures as futures,csv,gc,hashlib,io,itertools,json,math,multiprocessing as mp,os,shutil,sys
from collections import Counter
from fractions import Fraction as F
from pathlib import Path
import numpy as np
import zstandard as zstd
from production_finish import sha,dump,frames,array_rows,COSTS
from production_profile import minimum_records,PROFILE_MYSTERY
from mystery_extreme import MIX,COST,RTP,hidden_mean,integer_scale,verify_law
MODEL='the-gates-mystery-no-bonus-tease-20261214'
CHANGED=('MYSTERY','MYSTERY_EXTREME')
COUNTS={'BASE':260000,'CHANCE':260000,'FEATURE':240000,'BONUS':100000,'SUPER':100000,'MYSTERY':220000,'MYSTERY_EXTREME':140000}
STAGE=SOURCE=ENGINE=None

def initialize(stage):
 global STAGE,SOURCE,ENGINE
 STAGE=Path(stage);SOURCE=Path(json.loads((STAGE/'production_plan.json').read_text())['source'])
 sys.path.insert(0,str(STAGE/'source_snapshot'))
 import run
 ENGINE=run
 from super_duration import install_fitter_policy
 install_fitter_policy()
 from symbol_participation import install_fitter_policy as symbols
 symbols()

def check_source(stage):
 p=json.loads((stage/'inputs/source.json').read_text());source=Path(p['source'])
 for rel,h in p['hashes'].items():
  if sha(source/rel)!=h:raise ValueError('Verified input changed: '+rel)
 for rel,h in json.loads((stage/'production_phase_manifest.json').read_text())['sourceHashes'].items():
  if sha(stage/rel)!=h:raise ValueError('Frozen Mystery source changed: '+rel)
 return source

def prepare(source,stage):
 if stage==source or stage.is_relative_to(source):raise ValueError('Separate canonical staging required')
 report=json.loads((source/'configs/production_validation.json').read_text())
 if report['status']!='PASS_LOCAL_UPLOAD_FORMAT_AND_EXACT_MATH' or not report['statisticalProductionSignoff']:raise ValueError('Need fully verified100k shared source')
 original=json.loads((source/'production_plan.json').read_text())
 if original['modeCounts']!={**COUNTS,'MYSTERY_EXTREME':220000}:raise ValueError('Unexpected source support')
 stage.mkdir(parents=True,exist_ok=True)
 plan={**original,'buildProfile':PROFILE_MYSTERY,'minimumBooksPerMode':100000,'modeCounts':COUNTS,'poolCounts':{**original['poolCounts'],'mystery_none':20000},'source':str(source),'modelVersion':MODEL,'mysteryEntryPolicy':{'version':'mystery-entry-r1-r2-tease-r3-r6-20261214','firstKeyReels':[0,1],'anticipationReels':[2,3,4,5],'lastBonusKeyReel':5,'extremeMix':{t:float(p)for t,p in MIX.items()},'noBonusPayout':0},'interpretation':'100k minimum; Extreme20k blank+100k Super+20k Hidden, no Normal. Shared bonus inputs/laws retained; new legal entry boards.'}
 minimum_records(plan)
 path=stage/'production_plan.json'
 if path.exists():
  if json.loads(path.read_text())!=plan:raise ValueError('Resume plan changed')
  check_source(stage);return
 dump(path,plan)
 shutil.copytree(source/'source_snapshot',stage/'source_snapshot')
 for name in ['mystery_entry.py','mystery_extreme.py','build_mystery_entry.py','production_profile.py','build_mystery_extreme.py']:
  shutil.copy2(Path(__file__).parent/name,stage/'source_snapshot'/name)
 names=['production_plan.json','production_phase_manifest.json','fit_complete.json','configs/production_validation.json']
 names +=[f'pools/{g}.{suffix}'for g in ('normal','super','hidden')for suffix in ('jsonl.zst','metadata.json')]
 names +=[f'weights/{m}.{g}.json'for m,gs in [('MYSTERY',('normal','super','hidden')),('SUPER',('super',))]for g in gs]
 names +=[str(p.relative_to(source))for p in (source/'publish_files').iterdir()if p.is_file()]
 hashes={n:sha(source/n)for n in names}
 for mode in COSTS:
  p=report['modes'][mode]
  if hashes[f'publish_files/books_{mode}.jsonl.zst']!=p['sha256']or hashes[f'publish_files/lookUpTable_{mode}_0.csv']!=p['lookupSha256']:raise ValueError('Source public hash changed')
 dump(stage/'inputs/source.json',{'source':str(source),'hashes':hashes,'previousFullScansAndMath':True})
 dump(stage/'production_phase_manifest.json',{'sourceHashes':{str(p.relative_to(stage)):sha(p)for p in (stage/'source_snapshot').iterdir()if p.is_file()},'inputManifestSha256':sha(stage/'inputs/source.json')})

def checked_fit(stage):
 p=json.loads((stage/'fit_complete.json').read_text())
 for rel,h in p['hashes'].items():
  if sha(stage/rel)!=h:raise ValueError('Fitted Mystery input changed')
 return p

def fit(stage):
 initialize(stage);check_source(stage)
 if(stage/'fit_complete.json').exists():checked_fit(stage);return
 import capped_feasibility,production_solver
 capped_feasibility.solve_capped=production_solver.solve_capped
 from math_targets import LOOKUP_SCALE,TIER_POOL_SCALE,TIER_TARGET_MEANS,MYSTERY_TAIL_5000_TARGET,MYSTERY_TAIL_10000_TARGET,MYSTERY_TAIL_20000_TARGET,MYSTERY_CVAR_001_LIMIT_X
 from max_win_policy import TIER_MAX_PROBABILITY
 from symbol_participation import check as symbols
 from super_duration import verify as duration
 pools={g:json.loads((SOURCE/f'pools/{g}.metadata.json').read_text())for g in ('normal','super','hidden')}
 super_global=json.loads((SOURCE/'weights/SUPER.super.json').read_text());sw=integer_scale(super_global,TIER_POOL_SCALE)
 super_mean=F(sum(r['payoutMultiplier']*w for r,w in zip(pools['super'],sw)),100*TIER_POOL_SCALE)
 extra=[]
 for level,limit in [(500000,MYSTERY_TAIL_5000_TARGET),(1000000,MYSTERY_TAIL_10000_TARGET),(2000000,MYSTERY_TAIL_20000_TARGET)]:
  other=MIX['super']*F(sum(w for r,w in zip(pools['super'],sw)if r['payoutMultiplier']>=level),TIER_POOL_SCALE)
  extra.append(('tail',level,(limit-other)/MIX['hidden']))
 eta=18000;other=MIX['super']*F(sum(max(0,r['payoutMultiplier']-eta*100)*w for r,w in zip(pools['super'],sw)),100*TIER_POOL_SCALE)
 extra.append(('excess',eta,((MYSTERY_CVAR_001_LIMIT_X-eta)/1000-other)/MIX['hidden']))
 target=hidden_mean(super_mean)
 hw,diagnostics=ENGINE.fit_gate_weights(pools['hidden'],TIER_POOL_SCALE,target,atom_cap=F(1,100),max_probability=TIER_MAX_PROBABILITY['hidden'],extra_constraints=extra)
 ew={'none':[int(LOOKUP_SCALE*MIX['none']/20000)]*20000,'super':integer_scale(sw,int(LOOKUP_SCALE*MIX['super'])),'hidden':integer_scale(hw,int(LOOKUP_SCALE*MIX['hidden']))}
 from mystery_entry import compile_none
 none=ENGINE.summarize_book(compile_none(0));none['symbolMetrics']={}
 rows=[(none,w)for w in ew['none']]+[(r,w)for g in ('super','hidden')for r,w in zip(pools[g],ew[g])]
 law=verify_law(rows,LOOKUP_SCALE);report=ENGINE.mode_report('MYSTERY',rows)
 report['law']=law;report['symbolParticipation']=symbols(rows);report['superDuration']=duration(rows,'MYSTERY_EXTREME');report['hiddenTargetX']=str(target)
 for g,w in ew.items():dump(stage/f'weights/MYSTERY_EXTREME.{g}.json',w)
 for g in ('normal','super','hidden'):
  p=stage/f'weights/MYSTERY.{g}.json';p.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(SOURCE/f'weights/MYSTERY.{g}.json',p)
 dump(stage/'fit_report.json',report);dump(stage/'fit_diagnostics.json',diagnostics)
 paths=list((stage/'weights').glob('*.json'))+[stage/'fit_report.json',stage/'fit_diagnostics.json',stage/'inputs/source.json',stage/'production_phase_manifest.json']
 dump(stage/'fit_complete.json',{'status':'CORRECTED_MYSTERY_FIT_PASS_PENDING_PUBLICATION','hashes':{str(p.relative_to(stage)):sha(p)for p in paths}})
 print('FIT PASS: Extreme50% ZERO/35% Super/15% Hidden; Hidden mean',target,'RTP',law['rtpExact'],flush=True)

def groups(mode):return ('normal','super','hidden')if mode=='MYSTERY'else('none','super','hidden')

def publish_chunk(job):
 mode,start,g,lines,weights,meta=job;folder=STAGE/'publication_chunks'/mode;folder.mkdir(parents=True,exist_ok=True)
 done=folder/f'{start:09d}.done.json';frame=done.with_name(done.name.replace('.done.json','.zst'))
 key=hashlib.sha256(json.dumps([mode,start,g,weights,meta],sort_keys=True).encode()+''.join(lines).encode()+Path(__file__).read_bytes()).hexdigest()
 if done.exists():
  p=json.loads(done.read_text())
  if p['inputHash']!=key or sha(frame)!=p['sha256']:raise ValueError('Chunk resume changed')
  return str(done)
 from mystery_entry import compile_bonus,compile_none,check_entry
 from shared_bonus import bonus_plan_digest
 from artifacts import SDK_BOOK_KEYS
 raw=[];pays=[];largest=events=0
 for j,w in enumerate(weights):
  ident=start+j
  if g=='none':b=compile_none(ident)
  else:
   old=json.loads(lines[j]);r=meta[j]
   if old['poolId']!=r['poolId'] or old['payoutMultiplier']!=r['payoutMultiplier'] or bonus_plan_digest(old)!=r['generation']['sharedPlanDigest']:raise ValueError('Original plan/metadata mismatch')
   b=compile_bonus(old,ident)
   if bonus_plan_digest(b)!=r['generation']['sharedPlanDigest'] or b['payoutMultiplier']!=old['payoutMultiplier']:raise ValueError('Bonus input or evaluated payout changed')
  ENGINE.validate_book(b)
  if check_entry(b,mode)!=g:raise ValueError('Mystery branch mismatch')
  out=json.dumps({k:b[k]for k in SDK_BOOK_KEYS},separators=(',',':'),allow_nan=False).encode()+b'\n'
  if len(out)>1<<20:raise ValueError('Round exceeds1MiB')
  raw.append(out);pays.append(b['payoutMultiplier']);largest=max(largest,len(out));events+=len(b['events'])
 blob=b''.join(raw);frame.write_bytes(zstd.ZstdCompressor(level=6,write_checksum=True).compress(blob))
 dump(done,{'inputHash':key,'mode':mode,'group':g,'start':start,'records':len(weights),'sha256':sha(frame),'decodedSha256':hashlib.sha256(blob).hexdigest(),'payouts':pays,'maximumRoundBytes':largest,'events':events})
 return str(done)

def publish(stage,workers=6):
 initialize(stage);check_source(stage);checked_fit(stage)
 out=stage/'publish_files';out.mkdir(exist_ok=True)
 for mode in COSTS:
  if mode in CHANGED:continue
  for n in (f'books_{mode}.jsonl.zst',f'lookUpTable_{mode}_0.csv'):
   p=out/n
   if not p.exists():os.link(SOURCE/'publish_files'/n,p)
   if sha(p)!=sha(SOURCE/'publish_files'/n):raise ValueError('Reused mode changed')
 with futures.ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('spawn'),initializer=initialize,initargs=(str(stage),))as pool:
  for mode in CHANGED:
   proof=stage/f'published/{mode}.json';book=out/f'books_{mode}.jsonl.zst';lut=out/f'lookUpTable_{mode}_0.csv'
   if proof.exists():
    p=json.loads(proof.read_text())
    if sha(book)!=p['sha256']or sha(lut)!=p['lookupSha256']:raise ValueError('Completed publication changed')
    continue
   n=moment=total=decoded_bytes=events=maximum=0;decoded_hash=hashlib.sha256()
   params=zstd.ZstdCompressionParameters.from_level(12,window_log=21,threads=2)
   tb=book.with_suffix('.tmp');tl=lut.with_suffix('.tmp')
   with tb.open('wb')as raw,zstd.ZstdCompressor(compression_params=params).stream_writer(raw)as target,tl.open('w')as csvout:
    for g in groups(mode):
     ws=json.loads((stage/f'weights/{mode}.{g}.json').read_text());offset=0
     source=iter(frames(SOURCE/f'pools/{g}.jsonl.zst'))if g!='none'else None
     metas=iter(array_rows(SOURCE/f'pools/{g}.metadata.json'))if g!='none'else None
     while offset<len(ws):
      pending=[]
      for _ in range(workers*2):
       count=min(128,len(ws)-offset)
       if count<=0:break
       lines=list(itertools.islice(source,count))if source else []
       records=list(itertools.islice(metas,count))if metas else []
       w=ws[offset:offset+count];pending.append((pool.submit(publish_chunk,(mode,n+sum(len(v)for _,v in pending),g,lines,w,records)),w));offset+=count
      for job,w in pending:
       done=Path(job.result());p=json.loads(done.read_text());frame=done.with_name(done.name.replace('.done.json','.zst'))
       if p['start']!=n:raise ValueError('Chunk ordering mismatch')
       with frame.open('rb')as f,zstd.ZstdDecompressor().stream_reader(f)as d:
        for block in iter(lambda:d.read(4<<20),b''):target.write(block);decoded_hash.update(block);decoded_bytes+=len(block)
       for value,pay in zip(w,p['payouts']):csvout.write(f'{n},{value},{pay}\n');n+=1;total+=value;moment+=value*pay
       maximum=max(maximum,p['maximumRoundBytes']);events+=p['events']
      print('PUBLISH',mode,g,offset,'/',len(ws),flush=True)
      if shutil.disk_usage(stage).free<3*1024**3:raise RuntimeError('3GiB bounded rebuild reserve reached; earlier packages unchanged')
     if source and(next(source,None)is not None or next(metas,None)is not None):raise ValueError('Input coverage mismatch')
   if n!=COUNTS[mode]or abs(F(moment,total*100*COST)-RTP)>F(1,100000000)or tb.stat().st_size>=(1<<32)-1:raise ValueError('Published count/RTP/file size mismatch')
   os.replace(tb,book);os.replace(tl,lut)
   dump(proof,{'mode':mode,'records':n,'sha256':sha(book),'lookupSha256':sha(lut),'decodedSha256':decoded_hash.hexdigest(),'decodedBytes':decoded_bytes,'events':events,'maximumRoundBytes':maximum,'exactRtp':str(F(moment,total*100*COST))})
 shutil.copy2(SOURCE/'publish_files/index.json',out/'index.json')
 write_configs(stage)
 dump(stage/'published_complete.json',{'status':'MYSTERY_V2_PUBLISHED_PENDING_INDEPENDENT_SCAN','modelVersion':MODEL})

def write_configs(stage):
 if not(stage/'configs').exists():shutil.copytree(SOURCE/'configs',stage/'configs')
 if not(stage/'forces').exists():shutil.copytree(SOURCE/'forces',stage/'forces')
 fe_path=stage/'configs/config_fe_0_0_the_gates.json';fe=json.loads(fe_path.read_text());fe['theGates']['modelVersion']=MODEL
 fe['theGates']['mysteryExtreme']['mix']={t:float(p)for t,p in MIX.items()};fe['theGates']['mysteryEntryPolicy']=json.loads((stage/'production_plan.json').read_text())['mysteryEntryPolicy'];dump(fe_path,fe)
 config=json.loads((stage/'configs/config.json').read_text());config['frontendConfig']['sha256']=sha(fe_path)
 for shelf in config['bookShelfConfig']:
  mode=shelf['name'];shelf['bookLength']=COUNTS[mode]
  if mode=='MYSTERY_EXTREME':shelf['std']=json.loads((stage/'fit_report.json').read_text())['stdDevBaseBetX']/COST
  shelf['booksFile']['sha256']=sha(stage/'publish_files'/shelf['booksFile']['file']);shelf['tables'][0]['sha256']=sha(stage/'publish_files'/shelf['tables'][0]['file'])
 dump(stage/'configs/config.json',config)
 sim=json.loads((stage/'configs/simulation_report.json').read_text());sim['modelVersion']=MODEL;sim['modes']['MYSTERY_EXTREME']=json.loads((stage/'fit_report.json').read_text());dump(stage/'configs/simulation_report.json',sim)

def scan_chunk(job):
 done,rows,expected=job;done=Path(done);p=json.loads(done.read_text());frame=done.with_name(done.name.replace('.done.json','.zst'))
 if sha(frame)!=p['sha256']:raise ValueError('Frame hash mismatch')
 from mystery_entry import check_entry
 from shared_bonus import bonus_plan_digest
 from symbol_participation import symbol_metrics
 from reward_contract import reward_metrics
 from experience import experience
 found=[];none_digests=[];largest=events=0
 for j,line in enumerate(frames(frame)):
  b=json.loads(line);i,w,pay=rows[j];g=p['group'];e=expected[j]if expected else None
  if i!=p['start']+j or b['id']!=i or pay!=b['payoutMultiplier'] or w<=0 or w>=1<<64:raise ValueError('CSV/book identity or uint64 mismatch')
  if set(b)!={'id','events','payoutMultiplier','criteria','baseGameWins','freeGameWins'}:raise ValueError('SDK field mismatch')
  ENGINE.validate_book(b)
  if check_entry(b,p['mode'])!=g:raise ValueError('Wrong branch')
  if e:
   if pay!=e['payoutMultiplier']or bonus_plan_digest(b)!=e['generation']['sharedPlanDigest']:raise ValueError('Shared bonus/payout changed')
   if symbol_metrics(b['events'])!=e['symbolMetrics']or reward_metrics(b['events'])!=e['rewardMetrics']or experience(b['events'])!=e['experience']:raise ValueError('Bonus frequency/reward/experience metadata drift')
  else:none_digests.append(hashlib.sha256(json.dumps(next(v['board']for v in b['events']if v['type']=='reveal'),sort_keys=True).encode()).hexdigest())
  spins=sum(v['type']=='updateFreeSpin'for v in b['events']);bonus=F(str(b['freeGameWins']))
  if g=='super'and spins>=30 and bonus<500:raise ValueError('Super30 below500x')
  found.append((pay,w,g,spins,str(bonus)));largest=max(largest,len(line.encode()));events+=len(b['events'])
 if len(found)!=p['records']or len(found)!=len(rows)or largest!=p['maximumRoundBytes']or events!=p['events']:raise ValueError('Independent frame statistics mismatch')
 return {'rows':found,'noneDigests':none_digests}

def verify(stage,workers=6):
 initialize(stage);check_source(stage);checked_fit(stage)
 from production_repack import scan_single_frame
 from math_targets import LOOKUP_SCALE,MYSTERY_MIX
 from max_win_policy import TIER_MAX_PROBABILITY
 source_report=json.loads((SOURCE/'configs/production_validation.json').read_text());result={**source_report,'model':MODEL,'modes':{},'warnings':[],'drawsPerMode':20000000000,'seed':20261126,'publicationAcceptance':'NOT_UPLOADED_OR_STUDIO_ACCEPTED'}
 rng=np.random.default_rng(20261126)
 with futures.ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('spawn'),initializer=initialize,initargs=(str(stage),))as pool:
  for mode in COSTS:
   book=stage/f'publish_files/books_{mode}.jsonl.zst';lut=stage/f'publish_files/lookUpTable_{mode}_0.csv'
   ws=[];ps=[]
   with lut.open()as f:
    for n,row in enumerate(csv.reader(f)):
     if len(row)!=3 or any(not v.isdecimal()for v in row):raise ValueError('Non-uint CSV')
     i,w,p=map(int,row)
     if i!=n or not 0<w<1<<64:raise ValueError('LUT identity/weight mismatch')
     ws.append(w);ps.append(p)
   if len(ws)!=COUNTS[mode]or sum(ws)!=LOOKUP_SCALE:raise ValueError('LUT count/mass mismatch')
   exact=F(sum(w*p for w,p in zip(ws,ps)),100*COSTS[mode]*sum(ws))
   if abs(exact-RTP)>F(1,100000000):raise ValueError('Independent RTP mismatch')
   if mode not in CHANGED:
    old=source_report['modes'][mode]
    if sha(book)!=old['sha256']or sha(lut)!=old['lookupSha256']:raise ValueError('Reused mode not byte-identical')
    report={**old,'scanOrigin':'REUSED_BYTE_IDENTICAL_FULLY_VALIDATED_SOURCE'}
   else:
    proof=json.loads((stage/f'published/{mode}.json').read_text());n=0;mass=Counter();long=medium=recoup=super_mass=0;minimum=None;none=set();decoded=hashlib.sha256()
    for g in groups(mode):
     expected=iter(array_rows(SOURCE/f'pools/{g}.metadata.json'))if g!='none'else None
     files=[p for p in sorted((stage/'publication_chunks'/mode).glob('*.done.json'))if json.loads(p.read_text())['group']==g]
     intended=json.loads((stage/f'weights/{mode}.{g}.json').read_text());offset=0
     for batch_start in range(0,len(files),workers*2):
      jobs=[]
      for done in files[batch_start:batch_start+workers*2]:
       dp=json.loads(done.read_text());count=dp['records'];rows=[(n+j,ws[n+j],ps[n+j])for j in range(count)]
       if [r[1]for r in rows]!=intended[offset:offset+count]:raise ValueError('Published conditional weight law changed')
       records=list(itertools.islice(expected,count))if expected else []
       jobs.append((done,pool.submit(scan_chunk,(str(done),rows,records))));n+=count;offset+=count
      for done,job in jobs:
       scan=job.result();dp=json.loads(done.read_text());frame=done.with_name(done.name.replace('.done.json','.zst'))
       with frame.open('rb')as raw,zstd.ZstdDecompressor().stream_reader(raw)as d:
        for block in iter(lambda:d.read(4<<20),b''):decoded.update(block)
       for pay,w,t,spins,bonus_s in scan['rows']:
        mass[t]+=w
        if t=='super':
         super_mass+=w;bonus=F(bonus_s)
         if spins>=30:long+=w;minimum=bonus if minimum is None else min(minimum,bonus)
         if spins>=20:medium+=w;recoup+=w if bonus>=300 else 0
       for digest in scan['noneDigests']:
        if digest in none:raise ValueError('Duplicate no-bonus board')
        none.add(digest)
      print('INDEPENDENT SCAN',mode,n,'/',len(ws),flush=True)
     if offset!=len(intended)or(expected and next(expected,None)is not None):raise ValueError('Metadata/weight coverage mismatch')
    mix=MYSTERY_MIX if mode=='MYSTERY'else MIX
    if any(F(mass[t],LOOKUP_SCALE)!=p for t,p in mix.items())or set(mass)!=set(mix):raise ValueError('Exact mixture mismatch')
    if n!=len(ws)or(mode=='MYSTERY_EXTREME'and len(none)!=20000):raise ValueError('Unique outcome coverage mismatch')
    if super_mass and(F(long,super_mass)>F(1,100)or F(recoup,medium)<F(4,5)or minimum<500):raise ValueError('Super duration contract failed')
    expected_max=sum(mix[t]*TIER_MAX_PROBABILITY[t]for t in mix if t!='none')
    if F(sum(w for w,p in zip(ws,ps)if p==2500000),LOOKUP_SCALE)!=expected_max:raise ValueError('Max-win policy changed')
    transport=scan_single_frame(book)
    if transport['decodedSha256']!=decoded.hexdigest()or transport['decodedSha256']!=proof['decodedSha256']or transport['records']!=len(ws):raise ValueError('Actual single-frame payload differs from independently scanned chunks')
    report={'records':len(ws),'compressedBytes':book.stat().st_size,'sha256':sha(book),'lookupSha256':sha(lut),'exactRtp':str(exact),'rtp':float(exact),'zstdFrames':1,'decodedSha256':transport['decodedSha256'],'independentSerializationScan':True,'fullMathProjectionDigestMatch':True,'scanOrigin':'CURRENT_BUILD_FULL_EVENT_MATH_REPLAY','tierMix':{t:float(p)for t,p in mix.items()},'keysOnReels1And2':True,'anticipationEveryReel3Through6':True,'noNormalExtreme':mode=='MYSTERY_EXTREME','probability30PlusGivenSuper':str(F(long,super_mass)),'recoupProbabilityGiven20PlusSuper':str(F(recoup,medium)),'minimum30PlusBonusX':float(minimum),'maximumRoundBytes':proof['maximumRoundBytes'],'symbolParticipation':json.loads((stage/'fit_report.json').read_text())['symbolParticipation']if mode=='MYSTERY_EXTREME'else source_report['modes']['MYSTERY']['symbolParticipation']}
   if mode in CHANGED:
    import pickle
    proof=json.loads((stage/f'published/{mode}.json').read_text());dump(stage/f'configs/books_{mode}.verification.json',{'file_hash':sha(book),'num_entries':len(ws),'payout_hash':hashlib.md5(pickle.dumps(ps)).hexdigest(),'num_events':proof['events']})
   prob=np.asarray(ws,dtype=np.float64)/sum(ws);values=np.asarray(ps,dtype=np.float64)/(100*COSTS[mode]);draws=20000000000;sample=float(rng.multinomial(draws,prob)@values/draws);se=math.sqrt(float(prob@((values-float(exact))**2))/draws);ci=[sample-1.96*se,sample+1.96*se];passed=ci[0]>=.959 and ci[1]<=.963
   warning=[]
   if not passed:warning.append('Finite-LUT95% CI outside RTP tolerance')
   if abs(sample-float(exact))>1.96*se:warning.append('95% CI excludes exact law; seed retained, no seed shopping')
   report['simulation']={'draws':draws,'sampleRtp':sample,'standardError':se,'approx95Interval':ci,'statisticalConvergencePassed':passed};report['warnings']=warning
   result['warnings'] += [mode+': '+w for w in warning];result['modes'][mode]=report
   print('VERIFIED',mode,len(ws),str(exact),flush=True)
 result['statisticalProductionSignoff']=all(p['simulation']['statisticalConvergencePassed']for p in result['modes'].values())
 result['status']='PASS_LOCAL_UPLOAD_FORMAT_AND_EXACT_MATH';dump(stage/'configs/production_validation.json',result)
 return result

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('phase',choices=['prepare','fit','publish','verify']);p.add_argument('--source-stage',type=Path);p.add_argument('--stage',type=Path,required=True);p.add_argument('--workers',type=int,default=6);a=p.parse_args();stage=a.stage.resolve()
 if a.phase=='prepare':prepare(a.source_stage.resolve(),stage)
 elif a.phase=='fit':fit(stage)
 elif a.phase=='publish':publish(stage,a.workers)
 else:verify(stage,a.workers)
