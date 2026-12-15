"""Production fit + parallel full-replay publication. Never changes evaluated wins."""
import argparse,concurrent.futures as futures,contextlib,gc,hashlib,io,itertools,json,math,multiprocessing as mp,os,pickle,shutil,struct,sys,time
from pathlib import Path
from fractions import Fraction as F
import zstandard as zstd
from production_profile import minimum_records

STAGE=None;ENGINE=None
COSTS={'BASE':1,'CHANCE':2,'FEATURE':20,'BONUS':100,'SUPER':300,'MYSTERY':400,'MYSTERY_EXTREME':400}
GROUPS=('zero','base','feature','normal','super','hidden')
LIMIT=(1<<32)-1
MODEL='the-gates-production-7-super30-20261126'

def sha(p):
 h=hashlib.sha256()
 with p.open('rb')as f:
  for b in iter(lambda:f.read(8<<20),b''):h.update(b)
 return h.hexdigest()

def dump(p,v):
 p.parent.mkdir(parents=True,exist_ok=True);temp=p.with_suffix(p.suffix+'.tmp');temp.write_text(json.dumps(v,indent=2)+'\n');os.replace(temp,p)

def initialize(stage):
 global STAGE,ENGINE,MODEL
 STAGE=Path(stage);sys.path.insert(0,str(STAGE/'source_snapshot'))
 MODEL=json.loads((STAGE/'production_plan.json').read_text()).get('modelVersion',MODEL)
 import run
 ENGINE=run
 from super_duration import install_fitter_policy
 install_fitter_policy()
 if json.loads((STAGE/'production_plan.json').read_text()).get('symbolParticipationPolicy'):
  from symbol_participation import install_fitter_policy as install_symbols
  install_symbols()

def frames(path):
 with path.open('rb')as raw,zstd.ZstdDecompressor().stream_reader(raw)as stream:
  yield from io.TextIOWrapper(stream)

def array_rows(path):
 decoder=json.JSONDecoder();buf='';pos=0
 with path.open()as f:
  while True:
   if pos>len(buf)-4096:buf=buf[pos:]+f.read(1<<20);pos=0
   while pos<len(buf)and buf[pos]in' \n\r\t[,':pos+=1
   if pos<len(buf)and buf[pos]==']':return
   try:r,end=decoder.raw_decode(buf,pos)
   except json.JSONDecodeError:
    part=f.read(1<<20)
    if not part:raise
    buf=buf[pos:]+part;pos=0;continue
   yield r;pos=end

def verify_prepared(stage):
 plan=json.loads((stage/'production_plan.json').read_text())
 if plan.get('qualificationOnly'):
  return {'qualificationOnly':True}
 minimum_records(plan)
 proof={}
 phase=stage/'production_phase_manifest.json'
 if not phase.exists():raise ValueError('Missing frozen phase/source manifest')
 frozen=json.loads(phase.read_text())
 for file,h in {**frozen['sourceHashes'],**frozen.get('generationSourceHashes',{})}.items():
  if sha(stage/file)!=h:raise ValueError('Frozen source changed: '+file)
 for g,count in plan['poolCounts'].items():
  checkpoint=stage/'checkpoints'/f'{g}.json';r=json.loads(checkpoint.read_text())
  if r['records']!=count:raise ValueError('Prepared count mismatch')
  for file,key in [(f'pools/{g}.jsonl.zst','booksSha256'),(f'pools/{g}.metadata.json','metadataSha256')]+([(f'feature_tiers/pools/{g}.jsonl.zst','featureBooksSha256'),(f'feature_tiers/pools/{g}.metadata.json','featureMetadataSha256')]if g in ('normal','super','hidden')else[]):
   actual=sha(stage/file)
   if actual!=r[key]:raise ValueError('Fully replayed production input changed: '+file)
   proof[file]=actual
 return proof

def check_fit(stage):
 proof=json.loads((stage/'fit_complete.json').read_text())
 for file,h in proof['hashes'].items():
  if sha(stage/file)!=h:raise ValueError('Completed fit changed: '+file)
 return proof

def fit(stage):
 if json.loads((stage/'production_plan.json').read_text()).get('mysteryEntryPolicy'):
  from build_mystery_entry import fit as corrected_fit
  return corrected_fit(stage)
 initialize(stage)
 import capped_feasibility,production_solver
 capped_feasibility.solve_capped=production_solver.solve_capped
 from math_targets import MODE_GROUP_WEIGHTS,LOOKUP_SCALE,TIER_POOL_SCALE,TIER_TARGET_MEANS,MYSTERY_MIX,MYSTERY_TAIL_5000_TARGET,MYSTERY_TAIL_10000_TARGET,MYSTERY_TAIL_20000_TARGET,MYSTERY_CVAR_001_LIMIT_X
 from max_win_policy import TIER_MAX_PROBABILITY,check_max_policy
 from artifacts import mode_report
 from super_duration import verify as verify_super
 from mystery_extreme import MIX,hidden_mean,verify_law
 marker=stage/'fit_complete.json'
 if marker.exists():
  proof=json.loads(marker.read_text())
  for file,h in proof['hashes'].items():
   if sha(stage/file)!=h:raise ValueError('Completed fit changed')
  print('REUSED completed production fit',flush=True);return
 if not(stage/'prepared.json').exists():raise ValueError('Production support is not complete')
 prepared_hashes=verify_prepared(stage)
 pools={g:json.loads((stage/f'pools/{g}.metadata.json').read_text())for g in GROUPS}
 fp={t:json.loads((stage/f'feature_tiers/pools/{t}.metadata.json').read_text())for t in ['normal','super','hidden']};fp['feature']=pools['feature']
 labels={id(v):g for g,v in pools.items()};captured={}
 original=ENGINE.fit_gate_weights;visible_original=ENGINE.fit_visible_keys
 cache=stage/'fit_cache';cache.mkdir(exist_ok=True)
 def cached(records,total,mean,**kwargs):
  group=labels.get(id(records),'unknown');key_data={'group':group,'metaHash':sha(stage/f'pools/{group}.metadata.json'),'total':total,'mean':str(mean),'kwargs':{k:str(v)for k,v in kwargs.items()},'policyHash':sha(stage/'source_snapshot/super_duration.py')}
  key=hashlib.sha256(json.dumps(key_data,sort_keys=True).encode()).hexdigest();path=cache/(key+'.json')
  if path.exists():
   data=json.loads(path.read_text());w,report=data['weights'],data['report']
   if len(w)!=len(records)or sum(w)!=total or min(w)<1:raise ValueError('Fit cache shape mismatch')
   if abs(F(sum(r['payoutMultiplier']*v for r,v in zip(records,w)),100*total)-mean)>F(1,100000000):raise ValueError('Cached fit EV mismatch')
   print('REUSED fit '+group+' '+str(mean),flush=True)
  else:
   w,report=original(records,total,mean,**kwargs);dump(path,{'key':key_data,'weights':w,'report':report})
  if str(mean)==str(TIER_TARGET_MEANS.get(group)):captured[group]=w
  return w,report
 ENGINE.fit_gate_weights=cached
 weights,fits=ENGINE.fit_shared(pools,fp)
 equality=ENGINE.equality_report(pools,fp,weights)
 print('Fitting separate Extreme Hidden distribution...',flush=True)
 extra=[]
 for level,target in [(500000,MYSTERY_TAIL_5000_TARGET),(1000000,MYSTERY_TAIL_10000_TARGET),(2000000,MYSTERY_TAIL_20000_TARGET)]:
  other=sum(MIX[t]*F(sum(w for r,w in zip(pools[t],captured[t])if r['payoutMultiplier']>=level),TIER_POOL_SCALE)for t in ['normal','super'])
  allowance=(target-other)/MIX['hidden']
  if allowance<=0:raise ValueError('Extreme tail exhausted')
  extra.append(('tail',level,allowance))
 eta=18000
 other=sum(MIX[t]*F(sum(max(0,r['payoutMultiplier']-eta*100)*w for r,w in zip(pools[t],captured[t])),100*TIER_POOL_SCALE)for t in ['normal','super'])
 extra.append(('excess',eta,((MYSTERY_CVAR_001_LIMIT_X-eta)/1000-other)/MIX['hidden']))
 target_hidden=hidden_mean(TIER_TARGET_MEANS['normal'],TIER_TARGET_MEANS['super'])
 extreme_hidden,extreme_fit=cached(pools['hidden'],TIER_POOL_SCALE,target_hidden,atom_cap=F(1,100),max_probability=TIER_MAX_PROBABILITY['hidden'],extra_constraints=extra)
 ew={}
 for t in ['normal','super','hidden']:
  mass=LOOKUP_SCALE*MIX[t];factor,rem=divmod(mass,TIER_POOL_SCALE)
  if rem:raise ValueError('Unsafe Extreme integer scale')
  source=extreme_hidden if t=='hidden'else captured[t];ew[t]=[w*int(factor)for w in source]
 weights['MYSTERY_EXTREME']=ew
 reports={};duration={};weight_hashes={}
 for name in COSTS:
  groups=list(MIX)if name=='MYSTERY_EXTREME'else list(MODE_GROUP_WEIGHTS[name]);records=fp if name=='FEATURE'else pools
  rows=[(r,w)for g in groups for r,w in zip(records[g],weights[name][g])]
  reports[name]=mode_report('MYSTERY'if name=='MYSTERY_EXTREME'else name,rows);duration[name]=verify_super(rows,name)
  if json.loads((stage/'production_plan.json').read_text()).get('symbolParticipationPolicy'):
   from symbol_participation import check as check_symbols
   reports[name]['symbolParticipation']=check_symbols(rows)
  if name=='MYSTERY_EXTREME':verify_law(rows,LOOKUP_SCALE)
  else:check_max_policy(name,[r for r,w in rows],[w for r,w in rows])
  for g in groups:
   path=stage/f'weights/{name}.{g}.json';dump(path,weights[name][g]);weight_hashes[str(path.relative_to(stage))]=sha(path)
  print(f'FIT PASSED {name}: {reports[name]["books"]:,} books; RTP {reports[name]["weightedRtp"]:.12%}; Super {duration[name]}',flush=True)
 dump(stage/'fit_reports.json',reports);dump(stage/'fit_duration.json',duration);dump(stage/'fit_shared.json',equality)
 dump(stage/'fit_diagnostics.json',{'native':fits,'extreme':extreme_fit})
 weight_hashes.update({n:sha(stage/n)for n in ['fit_reports.json','fit_duration.json','fit_shared.json','fit_diagnostics.json']})
 weight_hashes.update({k:v for k,v in prepared_hashes.items()if k!='qualificationOnly'})
 dump(marker,{'status':'FULL_PRODUCTION_FITS_PASS_PENDING_PUBLICATION','hashes':weight_hashes,'model':MODEL})


def publish_chunk(job):
 mode,start,lines,weights,expected=job
 folder=STAGE/'publication_chunks'/mode;folder.mkdir(parents=True,exist_ok=True)
 key=f'{start:010d}';done=folder/(key+'.done.json')
 input_hash=hashlib.sha256(b''.join(x.encode()for x in lines)+json.dumps(weights).encode()+json.dumps(expected,sort_keys=True).encode()+Path(__file__).read_bytes()).hexdigest()
 if done.exists():
  proof=json.loads(done.read_text())
  if proof['inputHash']!=input_hash:raise ValueError('Publication resume inputs changed')
  if sha(folder/(key+'.jsonl.zst'))!=proof['compressedSha256']:raise ValueError('Publication frame changed')
  return str(done)
 from super_duration import allowed
 raw=[];payouts=[];events=0;maximum=0;super_counts=[0,0,0,0];minimum_long=None
 for j,(line,w,meta)in enumerate(zip(lines,weights,expected)):
  b=ENGINE.for_mode(json.loads(line),'MYSTERY'if mode=='MYSTERY_EXTREME'else mode,start+j,copy_book=False)
  if b['poolId']!=meta['poolId']or b['payoutMultiplier']!=meta['payoutMultiplier']:raise ValueError('Published private/meta mismatch')
  # Every private canonical/Feature record was fully mathematically replayed
  # during preparation. Exact canonical event equality proves publication did
  # not change any board, award, counter, cap or total; only mode envelopes vary.
  from artifacts import event_digest
  if event_digest(b['events'])!=meta['eventDigest']:raise ValueError('Published math payload differs from fully replayed record')
  alias='MYSTERY'if mode=='MYSTERY_EXTREME'else mode
  from math_targets import MODE_GROUP_WEIGHTS
  if b['criteria']not in MODE_GROUP_WEIGHTS[alias]:raise ValueError('Invalid mode criterion')
  trigger=next((e for e in b['events']if e['type']=='freeSpinTrigger'),None)
  selectors=[e for e in b['events']if e['type']=='mysterySelect']
  expected_source='mystery'if alias=='MYSTERY'else'buy'if alias in ('BONUS','SUPER')else'natural'
  if trigger and trigger['source']!=expected_source:raise ValueError('Wrong published trigger source')
  if alias=='MYSTERY':
   if not trigger or len(selectors)!=1 or any(selectors[0][k]!=trigger[k]for k in ('tier','positions','scatterCount')):raise ValueError('Invalid Mystery envelope')
  elif selectors:raise ValueError('Unexpected Mystery envelope')
  if any(e['index']!=i for i,e in enumerate(b['events'])):raise ValueError('Non-contiguous event indices')
  actual=meta
  if not allowed(actual):raise ValueError('Unsafe published Super path')
  # Whitespace only; boards/events/payouts are identical JSON values.
  text=json.dumps({k:b[k]for k in __import__('artifacts').SDK_BOOK_KEYS},separators=(',',':'),allow_nan=False)+'\n'
  encoded=text.encode();maximum=max(maximum,len(encoded))
  if len(encoded)>1<<20:raise ValueError('Published round exceeds 1MiB')
  if type(w)is not int or w<=0 or type(b['payoutMultiplier'])is not int or not 0<=b['payoutMultiplier']<1<<64:raise ValueError('Invalid uint64 publication row')
  raw.append(encoded);payouts.append(b['payoutMultiplier']);events+=len(b['events'])
  if actual['triggerTier']=='super':
   n=actual['experience']['freeSpins'];super_counts[0]+=w
   if n>=30:super_counts[1]+=w;minimum_long=actual['freeGameWins']if minimum_long is None else min(minimum_long,actual['freeGameWins'])
   if n>=20:
    super_counts[2]+=w
    if actual['freeGameWins']>=300:super_counts[3]+=w
 blob=zstd.ZstdCompressor(level=6,write_checksum=True).compress(b''.join(raw));out=folder/(key+'.jsonl.zst');temp=out.with_suffix('.tmp');temp.write_bytes(blob);os.replace(temp,out)
 proof={'mode':mode,'start':start,'records':len(lines),'inputHash':input_hash,'compressedSha256':sha(out),'decodedSha256':hashlib.sha256(b''.join(raw)).hexdigest(),'payouts':payouts,'events':events,'maximumRoundBytes':maximum,'superCounts':super_counts,'minimumLongBonusX':minimum_long,'fullMathematicalReplay':True,'coverage':'fully replayed private records + exact canonical published-event digest equality + mode-envelope validation'}
 dump(done,proof);return str(done)


def publish(stage,workers=6,chunk_size=128):
 if json.loads((stage/'production_plan.json').read_text()).get('mysteryEntryPolicy'):
  from build_mystery_entry import publish as corrected_publish
  return corrected_publish(stage,workers)
 initialize(stage)
 from math_targets import MODE_GROUP_WEIGHTS
 if not(stage/'fit_complete.json').exists():raise ValueError('No completed fit')
 check_fit(stage);verify_prepared(stage)
 plan=json.loads((stage/'production_plan.json').read_text());reports=json.loads((stage/'fit_reports.json').read_text());output=stage/'publish_files';output.mkdir(exist_ok=True)
 context=mp.get_context('spawn')
 with futures.ProcessPoolExecutor(max_workers=workers,mp_context=context,initializer=initialize,initargs=(str(stage),))as pool:
  for name in COSTS:
   done_file=stage/'published'/f'{name}.json';book=output/f'books_{name}.jsonl.zst';csv=output/f'lookUpTable_{name}_0.csv'
   if done_file.exists():
    proof=json.loads(done_file.read_text())
    if sha(book)!=proof['compressedSha256']or sha(csv)!=proof['lookupSha256']:raise ValueError('Completed publication changed')
    print('REUSED publication '+name,flush=True);continue
   groups=list(MODE_GROUP_WEIGHTS['MYSTERY'if name=='MYSTERY_EXTREME'else name]);private=stage/'feature_tiers'if name=='FEATURE'else stage
   # Exact same payload/schema for these paired modes; only selection weights differ.
   reuse='BASE'if name=='CHANCE'else'MYSTERY'if name=='MYSTERY_EXTREME'else None
   if reuse:
    if list(MODE_GROUP_WEIGHTS[reuse])!=groups:raise ValueError('Cannot reuse different group order')
    reference=json.loads((stage/'published'/f'{reuse}.json').read_text());source_book=output/f'books_{reuse}.jsonl.zst'
    if book.exists():
     if sha(book)!=reference['compressedSha256']:raise ValueError('Unexpected partial reused payload')
    else:os.link(source_book,book)
    n=0;moment=total=0;super_counts=[0,0,0,0];minimum_long=None
    with csv.open('w')as f:
     for g in groups:
      w=json.loads((stage/f'weights/{name}.{g}.json').read_text());i=0
      for i,r in enumerate(array_rows(private/f'pools/{g}.metadata.json')):
       value=w[i];f.write(f'{n},{value},{r["payoutMultiplier"]}\n');moment+=value*r['payoutMultiplier'];total+=value;n+=1
       if r['triggerTier']=='super':
        spins=r['experience']['freeSpins'];super_counts[0]+=value
        if spins>=30:super_counts[1]+=value;minimum_long=r['freeGameWins']if minimum_long is None else min(minimum_long,r['freeGameWins'])
        if spins>=20:
         super_counts[2]+=value
         if r['freeGameWins']>=300:super_counts[3]+=value
      if i+1!=len(w):raise ValueError('Reused lookup count mismatch')
    proof={**reference,'mode':name,'lookupSha256':sha(csv),'payloadReusedFrom':reuse,'records':n,'superCounts':super_counts,'minimumLongBonusX':minimum_long,'exactRtp':str(F(moment,total*100*COSTS[name]))}
    if abs(F(moment,total*100*COSTS[name])-F(961,1000))>F(1,100000000):raise ValueError('Reused-mode serialized RTP mismatch')
    if n!=plan['modeCounts'][name]:raise ValueError('Reused count mismatch')
    if super_counts[0]and(F(super_counts[1],super_counts[0])>F(1,100)or F(super_counts[3],super_counts[2])<F(4,5)or minimum_long<500):raise ValueError('Reused Super policy failed')
    dump(done_file,proof);print(f'PUBLISHED {name}: {n:,}, shared immutable {reuse} payload',flush=True);continue
   start=0;total=moment=0;payout_sequence=[];events=maximum=0;super_counts=[0,0,0,0];minimum_long=None
   temp_book=book.with_suffix('.tmp');temp_csv=csv.with_suffix('.tmp')
   decoded_hash=hashlib.sha256();decoded_bytes=0
   params=zstd.ZstdCompressionParameters.from_level(12,window_log=21,threads=2)
   with temp_book.open('wb')as raw_output,zstd.ZstdCompressor(compression_params=params).stream_writer(raw_output)as bout,temp_csv.open('w')as cout:
    for g in groups:
     weight=json.loads((stage/f'weights/{name}.{g}.json').read_text());root=stage if g=='feature'else private;source=iter(frames(root/f'pools/{g}.jsonl.zst'));meta=iter(array_rows(root/f'pools/{g}.metadata.json'));offset=0
     while offset<len(weight):
      pending=[]
      for _ in range(workers*2):
       count=min(chunk_size,len(weight)-offset)
       if count<=0:break
       lines=list(itertools.islice(source,count));records=list(itertools.islice(meta,count))
       if len(lines)!=count or len(records)!=count:raise ValueError('Truncated private publication input')
       pending.append(pool.submit(publish_chunk,(name,start,lines,weight[offset:offset+count],records)))
       offset+=count;start+=count
      for future in pending:
       done=Path(future.result());p=json.loads(done.read_text());frame=done.with_name(done.name.removesuffix('.done.json')+'.jsonl.zst')
       with frame.open('rb')as f,zstd.ZstdDecompressor().stream_reader(f)as decoded:
        while block:=decoded.read(4<<20):
         decoded_hash.update(block);decoded_bytes+=len(block);bout.write(block)
       values=weight # weights for CSV positions are read from the exact fitted group vector
       group_start=start-offset
       first=p['start']-group_start
       for j,payout in enumerate(p['payouts']):
        w=values[first+j];cout.write(f'{p["start"]+j},{w},{payout}\n');total+=w;moment+=w*payout
       payout_sequence.extend(p['payouts']);events+=p['events'];maximum=max(maximum,p['maximumRoundBytes']);super_counts=[a+b for a,b in zip(super_counts,p['superCounts'])]
       if p['minimumLongBonusX']is not None:minimum_long=p['minimumLongBonusX']if minimum_long is None else min(minimum_long,p['minimumLongBonusX'])
      print(f'PUBLISH {name}/{g}: {offset:,}/{len(weight):,}',flush=True)
      if shutil.disk_usage(stage).free<15*1024**3:raise RuntimeError('Disk reserve reached; immutable chunks/checkpoints retained')
     if next(source,None)is not None or next(meta,None)is not None:raise ValueError('Extra private input rows')
   if start!=plan['modeCounts'][name]or len(payout_sequence)!=start:raise ValueError('Production count mismatch')
   if abs(F(moment,total*100*COSTS[name])-F(961,1000))>F(1,100000000):raise ValueError('Published integer law RTP drift')
   if temp_book.stat().st_size>=LIMIT:raise RuntimeError(f'{name}: compressed game-logic >=4GiB; retain checked frames and recompress, never reduce support silently')
   if super_counts[0]:
    if F(super_counts[1],super_counts[0])>F(1,100)or F(super_counts[3],super_counts[2])<F(4,5)or minimum_long<500:raise ValueError('Serialized Super policy failed')
   os.replace(temp_book,book);os.replace(temp_csv,csv)
   proof={'mode':name,'records':start,'decodedSha256':decoded_hash.hexdigest(),'decodedBytes':decoded_bytes,'zstdFrames':1,'compressedSha256':sha(book),'lookupSha256':sha(csv),'payoutSequencePickleMd5':hashlib.md5(pickle.dumps(payout_sequence)).hexdigest(),'events':events,'maximumRoundBytes':maximum,'compressedBytes':book.stat().st_size,'fullMathematicalReplay':True,'coverage':'fully replayed private records + exact canonical published-event digest equality + mode-envelope validation','exactRtp':str(F(moment,total*100*COSTS[name])),'superCounts':super_counts,'minimumLongBonusX':minimum_long}
   dump(done_file,proof);print(f'PUBLISHED {name}: {start:,}, {book.stat().st_size:,} bytes; full replay PASS',flush=True)
 write_configs(stage,reports)


def write_configs(stage,reports):
 initialize(stage)
 from artifacts import write_configs as original,dump_json
 from super_duration import REWARD_KIND_TARGETS,POLICY_VERSION
 from mystery_extreme import MIX
 info={'gameId':'0_0_the_gates','modelVersion':MODEL,'production':not json.loads((stage/'production_plan.json').read_text()).get('qualificationOnly',False),'minimumBooksPerMode':0 if json.loads((stage/'production_plan.json').read_text()).get('qualificationOnly')else minimum_records(json.loads((stage/'production_plan.json').read_text())),'samplingScheme':'production-reused-evaluated-shared-plans-v1','seed':20261126,'booksPerModeByMode':json.loads((stage/'production_plan.json').read_text())['modeCounts'],'status':'FULL_VOLUME_LOCAL_CHECKS_PASSED_NOT_YET_STUDIO_ACCEPTED','sourceSnapshot':'source_snapshot'}
 original(stage,reports,info)
 index_path=stage/'publish_files/index.json';index=json.loads(index_path.read_text());index['modes'].append({'name':'MYSTERY_EXTREME','cost':400,'events':'books_MYSTERY_EXTREME.jsonl.zst','weights':'lookUpTable_MYSTERY_EXTREME_0.csv'});dump(index_path,index)
 fe_path=stage/'configs/config_fe_0_0_the_gates.json';fe=json.loads(fe_path.read_text());fe['betModes']['MYSTERY_EXTREME']={'cost':400,'rtp':.961,'max_win':25000,'feature':False,'buyBonus':True};fe['theGates']['modelVersion']=MODEL
 fe['theGates']['superDurationPolicy']={'version':POLICY_VERSION,'longSpins':30,'minimumBonusPayoutX':500,'maxConditionalProbability':.01,'mediumSpins':20,'recoupBonusPayoutX':300,'minimumConditionalRecoupProbability':.8,'rewardKindTargetsWhenWildEligible':{k:float(v)for k,v in REWARD_KIND_TARGETS.items()}}
 fe['theGates']['mysteryExtreme']={'mix':{k:float(v)for k,v in MIX.items()},'cost':400,'separateHiddenWeights':True};dump(fe_path,fe)
 symbol_policy=json.loads((stage/'production_plan.json').read_text()).get('symbolParticipationPolicy')
 if symbol_policy:
  fe['theGates']['symbolParticipationPolicy']=symbol_policy;dump(fe_path,fe)
 force_path=stage/'forces/force.json';force=json.loads(force_path.read_text());force['MYSTERY_EXTREME']={};dump(force_path,force);dump(stage/'forces/force_record_MYSTERY_EXTREME.json',[])
 cpath=stage/'configs/config.json';config=json.loads(cpath.read_text());config['frontendConfig']['sha256']=sha(fe_path);config['standardForceFile']['sha256']=sha(force_path)
 config['bookShelfConfig'].append({'name':'MYSTERY_EXTREME','cost':400,'rtp':.961,'feature':False,'buyBonus':True,'autoEndRoundDisabled':False,'maxWin':25000,'bookLength':reports['MYSTERY_EXTREME']['books'],'std':reports['MYSTERY_EXTREME']['stdDevBaseBetX']/400,'booksFile':{'file':'books_MYSTERY_EXTREME.jsonl.zst','sha256':sha(stage/'publish_files/books_MYSTERY_EXTREME.jsonl.zst')},'tables':[{'file':'lookUpTable_MYSTERY_EXTREME_0.csv','sha256':sha(stage/'publish_files/lookUpTable_MYSTERY_EXTREME_0.csv')}],'forceFile':{'file':'force_record_MYSTERY_EXTREME.json','sha256':sha(stage/'forces/force_record_MYSTERY_EXTREME.json')}});dump(cpath,config)
 simulation_path=stage/'configs/simulation_report.json';simulation=json.loads(simulation_path.read_text());simulation['rgsCompatibility']='Current official file-format spec accepts all nonnegative integer hundredths. Local file checks passed; Studio upload/live RGS acceptance not performed.';simulation['specSource']='https://stake-engine.com/docs/math/math-file-format';dump(simulation_path,simulation)
 dump(stage/'published_complete.json',{'status':'PRODUCTION_PUBLISHED_LOCAL_CHECKS_PASS_PENDING_FINAL_SCAN','model':MODEL,'booksByMode':info['booksPerModeByMode']})

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--qualification',action='store_true');p.add_argument('phase',choices=['fit','publish']);p.add_argument('--stage',type=Path,required=True);p.add_argument('--workers',type=int,default=6);a=p.parse_args();stage=a.stage.resolve()
 plan=json.loads((stage/'production_plan.json').read_text())
 if not a.qualification:minimum_records(plan)
 if a.phase=='fit':fit(stage)
 else:publish(stage,a.workers)
