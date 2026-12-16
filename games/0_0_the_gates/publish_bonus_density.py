"""Publish/replay ALL routes with hard Super/Hidden per-outcome density limits."""
import argparse,concurrent.futures as futures,csv,gc,hashlib,io,itertools,json,math,multiprocessing as mp,os,shutil,sys
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
import numpy as np
import zstandard as zstd
from build_bonus_density import sha,dump,frames,initialize,frozen,support,check_fit,COSTS,MODE_COUNTS,MODEL
STAGE=ENGINE=None

def init(stage):
 global STAGE,ENGINE
 import build_bonus_density as b
 b.initialize(stage);STAGE=Path(stage);ENGINE=b.ENGINE

def groups(mode):
 from math_targets import MODE_GROUP_WEIGHTS
 return ['none','super','hidden']if mode=='MYSTERY_EXTREME'else list(MODE_GROUP_WEIGHTS[mode])

def chunk(job):
 mode,start,g,lines,meta=job;folder=STAGE/'publication_chunks'/mode;folder.mkdir(parents=True,exist_ok=True);done=folder/f'{start:09d}.done.json';frame=done.with_name(done.name.replace('.done.json','.jsonl.zst'))
 identity=hashlib.sha256(json.dumps([mode,start,g,meta],sort_keys=True).encode()+''.join(lines).encode()+Path(__file__).read_bytes()).hexdigest()
 if done.exists():
  p=json.loads(done.read_text())
  if p['inputHash']!=identity or p['sha256']!=sha(frame):raise ValueError('Publication checkpoint changed')
  return str(done)
 from mystery_entry import compile_bonus,compile_none,check_entry
 from bonus_density import metrics
 from artifacts import event_digest,SDK_BOOK_KEYS
 from shared_bonus import bonus_plan_digest
 raw=[];pays=[];largest=events=0;density=[]
 for j in range(len(meta)):
  if g=='none':b=compile_none(start+j)
  else:
   old=json.loads(lines[j]);r=meta[j]
   if old['poolId']!=r['poolId']or old['payoutMultiplier']!=r['payoutMultiplier']or event_digest(old['events'])!=r['eventDigest']:raise ValueError('Private source/meta mismatch')
   if mode in('MYSTERY','MYSTERY_EXTREME'):
    b=compile_bonus(old,start+j)
    if bonus_plan_digest(b)!=r['generation']['sharedPlanDigest']:raise ValueError('Mystery input-plan changed')
   else:b=ENGINE.for_mode(old,mode,start+j,copy_book=False)
  ENGINE.validate_book(b);dm=metrics(b['events'])
  if mode in('MYSTERY','MYSTERY_EXTREME')and check_entry(b,mode)!=g:raise ValueError('Mystery entry incorrect')
  if g!='none'and dm!=meta[j]['densityMetrics']:raise ValueError('Density metric changed during mode publication')
  text=(json.dumps({k:b[k]for k in SDK_BOOK_KEYS},separators=(',',':'),allow_nan=False)+'\n').encode()
  if len(text)>1<<20:raise ValueError('Public round exceeds1MiB')
  raw.append(text);pays.append(b['payoutMultiplier']);largest=max(largest,len(text));events+=len(b['events'])
 blob=b''.join(raw);frame.write_bytes(zstd.ZstdCompressor(level=6).compress(blob));dump(done,{'inputHash':identity,'sha256':sha(frame),'start':start,'group':g,'mode':mode,'records':len(meta),'decodedSha256':hashlib.sha256(blob).hexdigest(),'payouts':pays,'maximumRoundBytes':largest,'events':events})
 return str(done)

def publish(stage,workers):
 init(stage);frozen(stage);support(stage);check_fit(stage)
 if not(stage/'publication_source.json').exists():
  shutil.copy2(Path(__file__),stage/'source_snapshot/publish_bonus_density.py');dump(stage/'publication_source.json',{'sha256':sha(Path(__file__))})
 if json.loads((stage/'publication_source.json').read_text())['sha256']!=sha(Path(__file__)):raise ValueError('Publication driver changed')
 out=stage/'publish_files';out.mkdir(exist_ok=True)
 with futures.ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('spawn'),initializer=init,initargs=(str(stage),))as pool:
  for mode in list(COSTS)[:-1]:
   proof=stage/f'published/{mode}.json';book=out/f'books_{mode}.jsonl.zst';lut=out/f'lookUpTable_{mode}_0.csv'
   if proof.exists():
    p=json.loads(proof.read_text())
    if sha(book)!=p['sha256']or sha(lut)!=p['lookupSha256']:raise ValueError('Completed publication changed')
    continue
   n=moment=total=decoded_bytes=events=maximum=0;digest=hashlib.sha256();tb=book.with_suffix('.tmp');tl=lut.with_suffix('.tmp');params=zstd.ZstdCompressionParameters.from_level(12,window_log=21,threads=2)
   with tb.open('wb')as raw,zstd.ZstdCompressor(compression_params=params).stream_writer(raw)as target,tl.open('w')as csvout:
    for g in groups(mode):
     ws=json.loads((stage/f'weights/{mode}.{g}.json').read_text());offset=0;root=stage/'feature_tiers'if mode=='FEATURE'and g!='feature'else stage
     source=iter(frames(root/f'pools/{g}.jsonl.zst'))if g!='none'else None;records=iter(json.loads((root/f'pools/{g}.metadata.json').read_text()))if g!='none'else None
     while offset<len(ws):
      jobs=[];pending=0
      for _ in range(workers*2):
       count=min(128,len(ws)-offset)
       if count<=0:break
       ls=list(itertools.islice(source,count))if source else[];ms=list(itertools.islice(records,count))if records else[{}]*count
       if (source and len(ls)!=count)or len(ms)!=count:raise ValueError('Truncated private support')
       w=ws[offset:offset+count];jobs.append((pool.submit(chunk,(mode,n+pending,g,ls,ms)),w));pending+=count;offset+=count
      for job,w in jobs:
       done=Path(job.result());p=json.loads(done.read_text());frame=done.with_name(done.name.replace('.done.json','.jsonl.zst'))
       if p['start']!=n:raise ValueError('Public sequence mismatch')
       with frame.open('rb')as f,zstd.ZstdDecompressor().stream_reader(f)as d:
        for block in iter(lambda:d.read(4<<20),b''):target.write(block);digest.update(block);decoded_bytes+=len(block)
       for value,pay in zip(w,p['payouts']):csvout.write(f'{n},{value},{pay}\n');n+=1;moment+=value*pay;total+=value
       maximum=max(maximum,p['maximumRoundBytes']);events+=p['events']
      print('PUBLISH',mode,g,offset,'/',len(ws),flush=True)
      if shutil.disk_usage(stage).free<15*1024**3:raise RuntimeError('15GiB publication reserve reached')
     if source and(next(source,None)is not None or next(records,None)is not None):raise ValueError('Extra source rows')
   if n!=MODE_COUNTS[mode]or abs(F(moment,total*100*COSTS[mode])-F(961,1000))>F(1,100000000)or tb.stat().st_size>=(1<<32)-1:raise ValueError('Published count/RTP/size failure')
   os.replace(tb,book);os.replace(tl,lut);dump(proof,{'mode':mode,'records':n,'sha256':sha(book),'lookupSha256':sha(lut),'decodedSha256':digest.hexdigest(),'decodedBytes':decoded_bytes,'maximumRoundBytes':maximum,'events':events,'exactRtp':str(F(moment,total*100*COSTS[mode]))})
 # DEGEN remains bit-for-bit unchanged, independently certified by its own verifier.
 degen=ROOT/'degen-staging';v=json.loads((degen/'validation.json').read_text())
 for name,key in [('books_DEGEN.jsonl.zst','sha256'),('lookUpTable_DEGEN_0.csv','lookupSha256')]:
  src=degen/'publish_files'/name;dest=out/name
  if sha(src)!=v[key]:raise ValueError('Original DEGEN changed')
  if not dest.exists():os.link(src,dest)
  if sha(dest)!=v[key]:raise ValueError('Reused DEGEN changed')
 dump(stage/'published/DEGEN.json',v)
 dump(out/'index.json',{'modes':[{'name':m,'cost':c,'events':f'books_{m}.jsonl.zst','weights':f'lookUpTable_{m}_0.csv'}for m,c in COSTS.items()]})
 config(stage)
 dump(stage/'publication_complete.json',{'status':'ALL8_DENSITY_BOOKS_PUBLISHED_PENDING_SCAN','model':MODEL})

ROOT=Path(__file__).parent

def config(stage):
 old=ROOT/'mystery-staging';shutil.copytree(old/'configs',stage/'configs',dirs_exist_ok=True);shutil.copytree(old/'forces',stage/'forces',dirs_exist_ok=True)
 reports=json.loads((stage/'fit_reports.json').read_text());fe_path=stage/'configs/config_fe_0_0_the_gates.json';fe=json.loads(fe_path.read_text())
 from bonus_density import POLICY
 fe['theGates']['modelVersion']=MODEL;fe['theGates']['bonusDensityPolicy']=POLICY;fe['betModes']['DEGEN']={'cost':1000,'rtp':.961,'max_win':25000,'feature':True,'buyBonus':False};dump(fe_path,fe)
 conf=json.loads((stage/'configs/config.json').read_text());conf['frontendConfig']['sha256']=sha(fe_path)
 template=conf['bookShelfConfig'][0].copy()
 for shelf in conf['bookShelfConfig']:
  m=shelf['name'];shelf['bookLength']=MODE_COUNTS[m];shelf['std']=reports[m]['stdDevBaseBetX']/COSTS[m];shelf['booksFile']['sha256']=sha(stage/'publish_files'/shelf['booksFile']['file']);shelf['tables'][0]['sha256']=sha(stage/'publish_files'/shelf['tables'][0]['file'])
 import copy
 shelf=copy.deepcopy(template);shelf.update(name='DEGEN',cost=1000,rtp=.961,feature=True,buyBonus=False,bookLength=100000)
 with (stage/'publish_files/lookUpTable_DEGEN_0.csv').open()as f:
  values=[tuple(map(int,row))for row in csv.reader(f)]
 total=sum(w for _,w,p in values);mean=sum(w*p for _,w,p in values)/(100000*total);shelf['std']=math.sqrt(sum(w*(p/100000-mean)**2 for _,w,p in values)/total)
 shelf['booksFile']={'file':'books_DEGEN.jsonl.zst','sha256':sha(stage/'publish_files/books_DEGEN.jsonl.zst')};shelf['tables']=[{'file':'lookUpTable_DEGEN_0.csv','sha256':sha(stage/'publish_files/lookUpTable_DEGEN_0.csv')}];dump(stage/'forces/force_record_DEGEN.json',[]);shelf['forceFile']={'file':'force_record_DEGEN.json','sha256':sha(stage/'forces/force_record_DEGEN.json')};conf['bookShelfConfig'].append(shelf)
 force=json.loads((stage/'forces/force.json').read_text());force['DEGEN']={};dump(stage/'forces/force.json',force);conf['standardForceFile']['sha256']=sha(stage/'forces/force.json');dump(stage/'configs/config.json',conf)
 dump(stage/'configs/simulation_report.json',{'modelVersion':MODEL,'method':'Exact full outcome law; stochastic finite-LUT verification separate','modes':reports})

def scan(job):
 done,rows,expected=job;done=Path(done);p=json.loads(done.read_text());frame=done.with_name(done.name.replace('.done.json','.jsonl.zst'))
 if sha(frame)!=p['sha256']:raise ValueError('Public frame changed')
 from bonus_density import metrics
 from mystery_entry import check_entry
 from shared_bonus import bonus_plan_digest
 from symbol_participation import symbol_metrics
 from experience import experience
 found=[];none=[]
 for j,line in enumerate(frames(frame)):
  b=json.loads(line);i,w,pay=rows[j];ENGINE.validate_book(b);dm=metrics(b['events']);g=p['group'];r=expected[j]if expected else None
  if i!=b['id']or pay!=b['payoutMultiplier']or i!=p['start']+j:raise ValueError('Public CSV/ID/payout mismatch')
  if r and(dm!=r['densityMetrics']or symbol_metrics(b['events'])!=r['symbolMetrics']or experience(b['events'])!=r['experience']):raise ValueError('Independent public experience drift')
  if r and r['triggerTier']and bonus_plan_digest(b)!=r['generation']['sharedPlanDigest']:raise ValueError('Shared bonus plan drift')
  if p['mode']in('MYSTERY','MYSTERY_EXTREME')and check_entry(b,p['mode'])!=g:raise ValueError('Mystery entry contract failure')
  if g=='none':none.append(hashlib.sha256(json.dumps(b['events'][1]['board'],sort_keys=True).encode()).hexdigest())
  found.append({'payoutMultiplier':pay,'triggerTier':r['triggerTier']if r else None,'freeGameWins':b['freeGameWins'],'experience':experience(b['events']),'symbolMetrics':symbol_metrics(b['events']),'densityMetrics':dm,'weight':w})
 if len(found)!=p['records']:raise ValueError('Frame length mismatch')
 return found,none

def verify(stage,workers):
 init(stage);frozen(stage);support(stage);check_fit(stage)
 if sha(Path(__file__))!=json.loads((stage/'publication_source.json').read_text())['sha256']or sha(stage/'source_snapshot/publish_bonus_density.py')!=sha(Path(__file__)):raise ValueError('Publication verifier source changed')
 from production_repack import scan_single_frame
 from super_duration import verify as duration
 from bonus_density import verify as density
 from symbol_participation import check as symbols
 from math_targets import LOOKUP_SCALE,MYSTERY_MIX
 from mystery_extreme import MIX
 from max_win_policy import expected_mode_max_probabilities,TIER_MAX_PROBABILITY
 result={'status':'PASS_LOCAL_UPLOAD_FORMAT_AND_EXACT_MATH','model':MODEL,'drawsPerMode':20000000000,'seed':20261216,'simulationMethod':'Fixed-seed multinomial draws from the actual finite LUT, not fresh engine MC','publicationAcceptance':'NOT_UPLOADED_OR_STUDIO_ACCEPTED','modes':{},'warnings':[]};rng=np.random.default_rng(20261216)
 with futures.ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('spawn'),initializer=init,initargs=(str(stage),))as pool:
  for mode,cost in COSTS.items():
   book=stage/f'publish_files/books_{mode}.jsonl.zst';lut=stage/f'publish_files/lookUpTable_{mode}_0.csv';w=[];pays=[]
   with lut.open()as f:
    for i,row in enumerate(csv.reader(f)):
     if len(row)!=3 or any(not v.isdecimal()for v in row):raise ValueError('Invalid uint64 CSV')
     ident,weight,pay=map(int,row)
     if ident!=i or not 0<weight<1<<64 or not 0<=pay<=2500000:raise ValueError('Lookup ID/weight/payout mismatch')
     w.append(weight);pays.append(pay)
   if len(w)!=MODE_COUNTS[mode]or sum(w)!=LOOKUP_SCALE:raise ValueError('Mode count/mass mismatch')
   exact=F(sum(a*b for a,b in zip(w,pays)),sum(w)*cost*100)
   if abs(exact-F(961,1000))>F(1,100000000):raise ValueError('Exact public RTP mismatch')
   rows=[];decoded=hashlib.sha256();n=0;seen_none=set()
   if mode=='DEGEN':
    prior=json.loads((ROOT/'degen-staging/validation.json').read_text())
    if sha(book)!=prior['sha256']or sha(lut)!=prior['lookupSha256']:raise ValueError('DEGEN is not unchanged')
    mode_report={**prior,'reusedByteIdentical':True,'rtp':float(exact)}
   else:
    for g in groups(mode):
     root=stage/'feature_tiers'if mode=='FEATURE'and g!='feature'else stage
     expected=iter(json.loads((root/f'pools/{g}.metadata.json').read_text()))if g!='none'else None
     files=[p for p in sorted((stage/'publication_chunks'/mode).glob('*.done.json'))if json.loads(p.read_text())['group']==g];intended=json.loads((stage/f'weights/{mode}.{g}.json').read_text());offset=0
     for start in range(0,len(files),workers*2):
      jobs=[]
      for done in files[start:start+workers*2]:
       dp=json.loads(done.read_text());count=dp['records'];csvrows=[(n+j,w[n+j],pays[n+j])for j in range(count)];meta=list(itertools.islice(expected,count))if expected else[]
       if [r[1]for r in csvrows]!=intended[offset:offset+count]:raise ValueError('Published conditional law drift')
       jobs.append((done,pool.submit(scan,(str(done),csvrows,meta))));n+=count;offset+=count
      for done,job in jobs:
       values,none=job.result();rows+=values
       for digest in none:
        if digest in seen_none:raise ValueError('Duplicate blank Mystery outcome')
        seen_none.add(digest)
       frame=done.with_name(done.name.replace('.done.json','.jsonl.zst'))
       with frame.open('rb')as raw,zstd.ZstdDecompressor().stream_reader(raw)as d:
        for block in iter(lambda:d.read(4<<20),b''):decoded.update(block)
      print('INDEPENDENT SCAN',mode,n,'/',len(w),flush=True)
     if offset!=len(intended)or(expected and next(expected,None)is not None):raise ValueError('Source coverage mismatch')
    proof=json.loads((stage/f'published/{mode}.json').read_text());transport=scan_single_frame(book)
    if transport['decodedSha256']!=decoded.hexdigest()or transport['decodedSha256']!=proof['decodedSha256']or transport['records']!=len(w)or sha(book)!=proof['sha256']or sha(lut)!=proof['lookupSha256']:raise ValueError('Public payload differs from scanned frames')
    weighted=[(r,r['weight'])for r in rows];density_report=density(weighted);super_report=duration(weighted,mode);symbols_report=symbols(weighted)
    if mode.startswith('MYSTERY'):
     mass=Counter()
     for r,weight in weighted:mass[r['triggerTier']or'none']+=weight
     mix=MIX if mode=='MYSTERY_EXTREME'else MYSTERY_MIX
     if set(mass)!=set(mix)or any(F(mass[t],LOOKUP_SCALE)!=v for t,v in mix.items()):raise ValueError('Mystery mixture drift')
    expected_max=sum(MIX[t]*TIER_MAX_PROBABILITY[t]for t in MIX if t!='none')if mode=='MYSTERY_EXTREME'else expected_mode_max_probabilities()[mode]
    if F(sum(weight for r,weight in weighted if r['payoutMultiplier']==2500000),LOOKUP_SCALE)!=expected_max:raise ValueError('Maximum payout probability drift')
    mode_report={'records':len(w),'rtp':float(exact),'exactRtp':str(exact),'sha256':sha(book),'lookupSha256':sha(lut),'zstdFrames':1,'decodedSha256':transport['decodedSha256'],'independentSerializationScan':True,'allChangedOutcomesFullyReplayed':True,'density':density_report,'superDuration':super_report,'symbolParticipation':symbols_report}
   if mode!='DEGEN':
    from math_targets import TAIL_LIMITS,MYSTERY_TAIL_5000_TARGET,MYSTERY_TAIL_10000_TARGET,MYSTERY_TAIL_20000_TARGET,MYSTERY_CVAR_001_LIMIT_X
    limits=dict(TAIL_LIMITS)
    if mode.startswith('MYSTERY'):limits.update({500000:MYSTERY_TAIL_5000_TARGET,1000000:MYSTERY_TAIL_10000_TARGET,2000000:MYSTERY_TAIL_20000_TARGET})
    atoms=Counter()
    for value,weight in zip(pays,w):atoms[value]+=weight
    for threshold,limit in limits.items():
     if F(sum(weight for value,weight in atoms.items()if value>=threshold),sum(w))>limit:raise ValueError('Public payout tail limit exceeded')
    remaining=sum(w)//1000;value=0
    for payout,weight in sorted(atoms.items(),reverse=True):
     take=min(remaining,weight);value+=take*payout;remaining-=take
     if not remaining:break
    cvar=F(value,(sum(w)//1000)*100)
    if mode.startswith('MYSTERY')and cvar>MYSTERY_CVAR_001_LIMIT_X:raise ValueError('Public Mystery CVaR limit exceeded')
    mode_report['tailProbabilities']={str(t):float(F(sum(weight for value,weight in atoms.items()if value>=t),sum(w)))for t in limits};mode_report['cvar001X']=float(cvar)
   prob=np.asarray(w,dtype=float)/sum(w);values=np.asarray(pays,dtype=float)/(100*cost);draws=20000000000;sample=float(rng.multinomial(draws,prob)@values/draws);se=math.sqrt(float(prob@((values-float(exact))**2))/draws);ci=[sample-1.96*se,sample+1.96*se];passed=ci[0]>=.959 and ci[1]<=.963
   mode_report['simulation']={'draws':draws,'sampleRtp':sample,'standardError':se,'approx95Interval':ci,'statisticalConvergencePassed':passed}
   if not passed:result['warnings'].append(mode+':95%CI outside RTP tolerance')
   if abs(sample-float(exact))>1.96*se:result['warnings'].append(mode+':95%CI excludes exact law; seed retained')
   result['modes'][mode]=mode_report;dump(stage/'configs/density_validation_progress.json',result)
   print('VERIFIED',mode,len(w),str(exact),flush=True);del rows;gc.collect()
 result['statisticalProductionSignoff']=all(r['simulation']['statisticalConvergencePassed']for r in result['modes'].values());dump(stage/'configs/production_validation.json',result)
 return result

def export(stage,destination):
 frozen(stage);check_fit(stage);report=json.loads((stage/'configs/production_validation.json').read_text())
 if report['model']!=MODEL or not report['statisticalProductionSignoff']:raise ValueError('No complete converged verification')
 # An individual95% CI can exclude the exact law by chance; retain/declare it.
 # Never seed-shop. Every CI must still fit inside the fixed RTP tolerance above.
 if destination.exists()and any(destination.iterdir()):raise ValueError('Refuse to replace prior release')
 index=json.loads((stage/'publish_files/index.json').read_text());expected={'index.json'}|{m[k]for m in index['modes']for k in('events','weights')}
 if len(expected)!=17 or [m['name']for m in index['modes']]!=list(COSTS)or set(p.name for p in(stage/'publish_files').iterdir())!=expected:raise ValueError('Eight-mode publication file set mismatch')
 for m in index['modes']:
  p=report['modes'][m['name']]
  if m['cost']!=COSTS[m['name']]or sha(stage/'publish_files'/m['events'])!=p['sha256']or sha(stage/'publish_files'/m['weights'])!=p['lookupSha256']:raise ValueError('Validated mode bytes/contract changed')
 out=destination/'maths';out.mkdir(parents=True)
 for name in sorted(expected):os.link(stage/'publish_files'/name,out/name)
 v=destination/'validation';shutil.copytree(stage/'configs',v/'configs');shutil.copytree(stage/'source_snapshot',v/'source_snapshot',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 for n in['production_plan.json','source_manifest.json','generation_complete.json','fit_complete.json','fit_reports.json','fit_diagnostics.json','shared_plan_law.json','publication_complete.json','publication_source.json']:shutil.copy2(stage/n,v/n)
 for n in['pilot-fit','generate','fit','publish','verify','unit']:
  p=Path('/private/tmp/gates-density-'+n+'.log')
  if p.exists():shutil.copy2(p,v/p.name)
 (destination/'README.txt').write_text('''The Gates — hard Super/Hidden density fix — maths only, no ZIP/frontend.
Upload all17 files inside maths/: index.json +8 books +8 lookup tables.
Every Super/Hidden outcome, including natural/Feature/Mystery routes:<=50% blank
spins,<=5 consecutive blanks,<=1 retrigger,<=30 added spins,<=45 actual spins.
Same cascade proposal at every spin index; no colder post15 branch.
Initial15 spins and retrigger+15 unchanged; reward availability is capped and
renormalized, not silently awarded beyond the budget. Super retrigger nominal
weight0.1% (formerly0.5%) to coexist with<=1% Super30+ probability and one-retrigger cap.
All8 RTPs meet96.1%;25,000x cap, Super30+>=500x bonus-only at<=1%,80% Super20+
>=300x, original risk/maximum-win and premium constraints retained.
Mystery65/30/5 unchanged; Extreme50% ZERO/35% Super/15% Hidden, no Normal.
DEGEN100k book/CSV reused bit-for-bit. Other support freshly rebuilt because old
seven payloads had been removed locally. No accepted source files overwritten.
Each changed public outcome replayed and compared to its source metadata, bonus
plan, density/symbol/experience metrics and exact weights; full single-frame scan.
20B finite-LUT selections/mode, not fresh gameplay MC. Local pass is not Studio
acceptance or live-RGS certification. Game info/frontend update not included.
''')
 with (destination/'README.txt').open('a')as f:f.write('\nFinite-LUT sampling warnings (retained; no seed retries):\n'+('\n'.join(report['warnings'])or'None')+'\n')
 dump(destination/'READY.json',{'status':'ALL8_LOCAL_MATH_READY_NOT_STUDIO_ACCEPTED','modelVersion':MODEL,'frontendIncluded':False,'samplingWarnings':report['warnings'],'recordsByMode':MODE_COUNTS,'sha256':{str(p.relative_to(destination)):sha(p)for p in destination.rglob('*')if p.is_file()}})
 print('EXPORTED',out,flush=True)

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('phase',choices=['publish','verify','export']);p.add_argument('--stage',type=Path,required=True);p.add_argument('--workers',type=int,default=6);p.add_argument('--destination',type=Path);a=p.parse_args();s=a.stage.resolve()
 if a.phase=='publish':publish(s,a.workers)
 elif a.phase=='verify':verify(s,a.workers)
 else:export(s,a.destination.resolve())
