"""Full deterministic100k-outcome DEGEN book pipeline. No frontend or live wagering.
The existing seven modes are referenced by their accepted index only; their book
bytes are never generated, altered, faked or declared present when absent.
"""
import argparse,concurrent.futures as futures,csv,gc,hashlib,io,itertools,json,math,multiprocessing as mp,os,shutil,sys
from collections import Counter,defaultdict
from fractions import Fraction as F
from pathlib import Path
import numpy as np
import zstandard as zstd
from scipy.optimize import linprog
from scipy.sparse import csr_matrix,hstack,vstack,diags

ROOT=Path(__file__).parent
MODE='DEGEN';STAGE=None;ENGINE=None

def sha(path):
 with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def dump(path,obj):
 path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_suffix(path.suffix+'.tmp');temp.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n');os.replace(temp,path)
def frames(path):
 with path.open('rb')as raw,zstd.ZstdDecompressor().stream_reader(raw)as d:yield from io.TextIOWrapper(d)
def initialize(stage):
 global STAGE,ENGINE
 STAGE=Path(stage);sys.path.insert(0,str(STAGE/'source_snapshot'))
 import degen1000
 ENGINE=degen1000

def frozen(stage):
 p=json.loads((stage/'source_manifest.json').read_text())
 for n,h in p['hashes'].items():
  if sha(stage/n)!=h:raise ValueError('Frozen source changed:'+n)
 return p

def prepare(stage,engine_source,previous_bundle,count):
 if count<100000:raise ValueError('Production requires100k unique outcomes')
 if stage.exists()and(stage/'production_plan.json').exists():
  p=json.loads((stage/'production_plan.json').read_text())
  if p['count']!=count:raise ValueError('Resume volume changed')
  frozen(stage);return
 stage.mkdir(parents=True,exist_ok=True)
 if not(engine_source/'gates_math.py').is_file():raise ValueError('Missing frozen math engine')
 shutil.copytree(engine_source,stage/'source_snapshot',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 for n in ['degen1000.py','build_degen1000.py','test_degen1000.py']:shutil.copy2(ROOT/n,stage/'source_snapshot'/n)
 index=previous_bundle/'validation/configs/config.json'
 config=json.loads(index.read_text());modes=[{'name':m['name'],'cost':m['cost'],'events':m['booksFile']['file'],'weights':m['tables'][0]['file']}for m in config['bookShelfConfig']]
 if [m['name']for m in modes]!=['BASE','CHANCE','FEATURE','BONUS','SUPER','MYSTERY','MYSTERY_EXTREME']:raise ValueError('Unexpected prior seven-mode contract')
 dump(stage/'inputs/previous_index.json',{'modes':modes})
 shutil.copy2(previous_bundle/'READY.json',stage/'inputs/previous_READY.json')
 prior=json.loads((previous_bundle/'READY.json').read_text());available={}
 for m in modes:
  for n in(m['events'],m['weights']):
   p=previous_bundle/'maths'/n;expected=prior['sha256'].get('maths/'+n)
   available[n]={'available':p.is_file(),'expectedSha256':expected}
   if p.is_file()and sha(p)!=expected:raise ValueError('Prior files no longer match their accepted manifest')
 dump(stage/'inputs/prior_availability.json',available)
 dump(stage/'production_plan.json',{'modelVersion':'the-gates-degen1000-20261216','count':count,'seed':20261216,'mode':'DEGEN','cost':1000,'initialMultiplier':1000,'rtp':.961,'cap':25000,'spinCount':1,'bonusTrigger':False,'additiveGates':True,'previousBundle':str(previous_bundle),'oldModesModified':False,'riskDefaults':{'maximumWinProbability':'1/250000','positiveExactPayoutAtomCap':.03,'tail5000':.009,'tail10000':.0045,'tail20000':.0003,'cvar001LimitX':20000},'defaultsAre':'Engineering assumptions for the new mode, not a promised minimum payout or old-mode change','frontendStatus':'NOT_STARTED_BOOKS_FIRST'})
 dump(stage/'source_manifest.json',{'engineSource':str(engine_source),'hashes':{str(p.relative_to(stage)):sha(p)for p in (stage/'source_snapshot').iterdir()if p.is_file()},'inputHashes':{str(p.relative_to(stage)):sha(p)for p in(stage/'inputs').iterdir()if p.is_file()}})

def chunk(job):
 start,count=job;folder=STAGE/'chunks';folder.mkdir(exist_ok=True);done=folder/f'{start:09d}.done.json';book=folder/f'{start:09d}.jsonl.zst';meta=folder/f'{start:09d}.metadata.json'
 code=sha(STAGE/'source_snapshot/degen1000.py')
 if done.exists():
  p=json.loads(done.read_text())
  if p['start']!=start or p['records']!=count or p['codeSha256']!=code or p['sha256']!=sha(book)or p['metadataSha256']!=sha(meta):raise ValueError('Generation chunk changed')
  return str(done)
 rows=[];digests=set();maximum=events=0;decoded=hashlib.sha256();size=0
 temp=book.with_suffix('.tmp')
 with temp.open('wb')as raw,zstd.ZstdCompressor(level=6).stream_writer(raw)as out:
  for i in range(start,start+count):
   b=ENGINE.generate(i);r=ENGINE.validate(b)
   if r['eventDigest']in digests:raise ValueError('Duplicate outcome')
   digests.add(r['eventDigest']);text=(json.dumps(b,separators=(',',':'),allow_nan=False)+'\n').encode()
   if len(text)>1<<20:raise ValueError('Round exceeds1MiB')
   out.write(text);decoded.update(text);size+=len(text);rows.append(r);maximum=max(maximum,len(text));events+=r['events']
 os.replace(temp,book);dump(meta,rows)
 dump(done,{'start':start,'records':count,'sha256':sha(book),'metadataSha256':sha(meta),'codeSha256':code,'decodedSha256':decoded.hexdigest(),'decodedBytes':size,'maximumRoundBytes':maximum,'events':events})
 print('GENERATED',start+count,flush=True);return str(done)

def metadata(stage):
 result=[];seen=set();count=0
 for done in sorted((stage/'chunks').glob('*.done.json')):
  p=json.loads(done.read_text());meta=done.with_name(done.name.replace('.done.json','.metadata.json'));book=done.with_name(done.name.replace('.done.json','.jsonl.zst'))
  if p['start']!=count or p['sha256']!=sha(book)or p['metadataSha256']!=sha(meta):raise ValueError('Generation proof changed')
  rows=json.loads(meta.read_text())
  if len(rows)!=p['records']:raise ValueError('Metadata count mismatch')
  for r in rows:
   if r['id']!=count or r['eventDigest']in seen:raise ValueError('Duplicate/out-of-order outcome')
   seen.add(r['eventDigest']);count+=1
  result.extend(rows)
 if count!=json.loads((stage/'production_plan.json').read_text())['count']:raise ValueError('Incomplete generated support')
 return result

def generate(stage,workers):
 initialize(stage);frozen(stage);n=json.loads((stage/'production_plan.json').read_text())['count']
 with futures.ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('spawn'),initializer=initialize,initargs=(str(stage),))as pool:
  for _ in pool.map(chunk,[(i,min(500,n-i))for i in range(0,n,500)],chunksize=1):pass
 rows=metadata(stage);dump(stage/'generation_complete.json',{'records':len(rows),'uniqueEventPaths':len(rows),'allOutcomesFullyReplayed':True,'chunkProofs':{str(p.relative_to(stage)):sha(p)for p in(stage/'chunks').glob('*.done.json')}})

def check_fit(stage):
 proof=json.loads((stage/'fit_complete.json').read_text())
 for n,h in proof['hashes'].items():
  if sha(stage/n)!=h:raise ValueError('Fitted inputs changed:'+n)
 return proof

def risk(rows,weights):
 total=sum(weights);moment=sum(r['payout']*w for r,w in zip(rows,weights));exact=F(moment,100*ENGINE.COST*total)
 if exact!=ENGINE.RTP:raise ValueError('RTP is not exactly96.1%')
 if any(type(w)is not int or w<=0 for w in weights):raise ValueError('Nonpositive/noninteger weight')
 atoms=Counter()
 for r,w in zip(rows,weights):atoms[r['payout']]+=w
 if F(atoms[2500000],total)!=ENGINE.MAX_PROBABILITY:raise ValueError('Maximum probability mismatch')
 if any(F(w,total)>F(3,100)for p,w in atoms.items()if 0<p<2500000):raise ValueError('Positive exact payout atom exceeds3%')
 for level,limit in ENGINE.TAIL_LIMITS.items():
  if F(sum(w for p,w in atoms.items()if p>=level),total)>limit:raise ValueError('Tail limit exceeded')
 remaining=total//1000;value=0
 for p,w in sorted(atoms.items(),reverse=True):
  taken=min(remaining,w);value+=p*taken;remaining-=taken
  if not remaining:break
 cvar=F(value,(total//1000)*100)
 if cvar>20000:raise ValueError('CVaR exceeds20000x')
 symbols=Counter();clusters=0
 for r,w in zip(rows,weights):
  for s,n in r['clusters'].items():symbols[s]+=n*w;clusters+=n*w
 return {'records':len(rows),'rtpExact':str(exact),'rtp':float(exact),'meanPayoutX':moment/(100*total),'hitRate':1-atoms[0]/total,'maxWinProbability':str(F(atoms[2500000],total)),'tailProbabilities':{str(k):float(F(sum(w for p,w in atoms.items()if p>=k),total))for k in ENGINE.TAIL_LIMITS},'cvar001X':float(cvar),'maxBookProbability':max(weights)/total,'effectiveBooks':total*total/sum(w*w for w in weights),'weightedSymbolClusterShare':{s:w/clusters for s,w in symbols.items()},'symbolSharesNotBonusFloors':'Single paid spin, not an actual bonus; existing bonus70%/25%/2% contracts unchanged','totalWeight':total,'maxPayoutX':max(atoms)/100}

def fit(stage):
 initialize(stage);frozen(stage)
 if(stage/'fit_complete.json').exists():check_fit(stage);return
 rs=metadata(stage);hist=defaultdict(list)
 for i,r in enumerate(rs):hist[r['payout']].append(i)
 values=sorted(hist);counts=np.asarray([len(hist[p])for p in values],dtype=float);k=len(values);total=5265000000000000
 if not(0 in hist and 2500000 in hist):raise ValueError('Need zero and maximum support')
 eq=np.zeros((3,k+1));eq[0,:k]=1;eq[1,:k]=np.asarray(values)/2500000;eq[2,values.index(2500000)]=1
 rhs=[1,961*100/2500000,float(ENGINE.MAX_PROBABILITY)]
 rows=[];bounds=[];names=[]
 for i,v in enumerate(values):bounds.append((int(counts[i])/total,float(ENGINE.MAX_PROBABILITY)if v==2500000 else .0299 if v else None))
 bounds.append((0,None))
 rows.extend(np.column_stack((np.eye(k),-counts)).tolist());limits=[0.]*k
 for level,cap in ENGINE.TAIL_LIMITS.items():rows.append([int(v>=level)for v in values]+[0]);limits.append(float(cap)*.999);names.append('tail'+str(level))
 eta=10000;rows.append([max(0,v/100-eta)for v in values]+[0]);limits.append((20000-eta)/1000*.999)
 objective=np.zeros(k+1);objective[-1]=1
 solution=linprog(objective,A_ub=csr_matrix(rows),b_ub=limits,A_eq=csr_matrix(eq),b_eq=rhs,bounds=bounds,method='highs',options={'primal_feasibility_tolerance':1e-9,'dual_feasibility_tolerance':1e-9})
 if not solution.success:raise RuntimeError('DEGEN constrained fit infeasible:'+solution.message)
 masses=[max(int(counts[i]),math.floor(solution.x[i]*total))for i in range(k)]
 maxid=values.index(2500000);masses[maxid]=int(total*ENGINE.MAX_PROBABILITY)
 movable=[i for i in range(k)if i!=maxid];rest=total-sum(masses)
 if rest>=0:
  for i in sorted(movable,key=lambda i:solution.x[i]*total-masses[i],reverse=True):
   if not rest:break
   take=min(rest,10**9);masses[i]+=take;rest-=take
 else:
  for i in sorted(movable,key=lambda i:masses[i]-counts[i],reverse=True):
   take=min(-rest,masses[i]-int(counts[i]));masses[i]-=take;rest+=take
   if not rest:break
 if rest:raise ValueError('Integer mass allocation failed')
 from weight_lookups import correct_moment
 bands=[sum(v>=l for l in(500000,1000000,2000000))for v in values]
 residual=correct_moment(values,masses,{maxid},96100*total,bands)
 if residual:raise ValueError('Exact moment repair failed:'+str(residual))
 weights=[0]*len(rs)
 for v,m in zip(values,masses):
  q,rem=divmod(m,len(hist[v]))
  if q<1:raise ValueError('Outcome support lost positive weight')
  for j,i in enumerate(hist[v]):weights[i]=int(q+(j<rem))
 report=risk(rs,weights);report.update(payoutAtoms=k,fitObjective='Minimize maximum per-outcome probability via equal weighting within real evaluated payout classes; no outcomes cloned',solver='HiGHS',seed=ENGINE.SEED)
 dump(stage/'weights.json',weights);dump(stage/'fit_report.json',report)
 paths=[stage/'weights.json',stage/'fit_report.json',stage/'generation_complete.json',stage/'source_manifest.json']
 dump(stage/'fit_complete.json',{'status':'DEGEN1000_EXACT_FIT_PASS_PENDING_PUBLICATION','hashes':{str(p.relative_to(stage)):sha(p)for p in paths}})
 print('FIT PASS',json.dumps(report),flush=True)

def publish(stage):
 initialize(stage);frozen(stage);check_fit(stage);weights=json.loads((stage/'weights.json').read_text());out=stage/'publish_files';out.mkdir(exist_ok=True)
 book=out/'books_DEGEN.jsonl.zst';lut=out/'lookUpTable_DEGEN_0.csv';proof=stage/'publication_complete.json'
 if proof.exists():
  p=json.loads(proof.read_text())
  if sha(book)!=p['sha256']or sha(lut)!=p['lookupSha256']:raise ValueError('Completed publication changed')
  return
 digest=hashlib.sha256();size=n=maximum=events=0;tb=book.with_suffix('.tmp');tl=lut.with_suffix('.tmp');params=zstd.ZstdCompressionParameters.from_level(12,window_log=21,threads=2)
 with tb.open('wb')as raw,zstd.ZstdCompressor(compression_params=params).stream_writer(raw)as stream,tl.open('w')as csvout:
  for done in sorted((stage/'chunks').glob('*.done.json')):
   p=json.loads(done.read_text());path=done.with_name(done.name.replace('.done.json','.jsonl.zst'))
   if p['start']!=n or sha(path)!=p['sha256']:raise ValueError('Source chunk changed')
   for line in frames(path):
    b=json.loads(line);r=ENGINE.validate(b)
    if b['id']!=n:raise ValueError('Public ID mismatch')
    encoded=line.encode();stream.write(encoded);digest.update(encoded);size+=len(encoded);maximum=max(maximum,len(encoded));events+=r['events']
    csvout.write(f'{n},{weights[n]},{b["payoutMultiplier"]}\n');n+=1
   print('PUBLISH DEGEN',n,flush=True)
 if n!=len(weights)or tb.stat().st_size>=(1<<32)-1:raise ValueError('Count/file size publication failure')
 os.replace(tb,book);os.replace(tl,lut)
 addition={'name':'DEGEN','cost':1000,'events':book.name,'weights':lut.name}
 prior=json.loads((stage/'inputs/previous_index.json').read_text());prior['modes'].append(addition)
 dump(out/'index.json',prior);dump(stage/'mode_definition.json',addition)
 dump(proof,{'status':'DEGEN_PUBLISHED_PENDING_SCAN','records':n,'sha256':sha(book),'lookupSha256':sha(lut),'decodedSha256':digest.hexdigest(),'decodedBytes':size,'maximumRoundBytes':maximum,'events':events})

def verify(stage):
 initialize(stage);frozen(stage);check_fit(stage);proof=json.loads((stage/'publication_complete.json').read_text());book=stage/'publish_files/books_DEGEN.jsonl.zst';lut=stage/'publish_files/lookUpTable_DEGEN_0.csv'
 if sha(book)!=proof['sha256']or sha(lut)!=proof['lookupSha256']:raise ValueError('Publication changed')
 from production_repack import scan_single_frame
 transport=scan_single_frame(book)
 if transport['decodedSha256']!=proof['decodedSha256']or transport['records']!=proof['records']:raise ValueError('Public payload differs from scanned source')
 rows=[];weights=[];seen=set();n=events=largest=0;decoded=hashlib.sha256()
 with lut.open()as f:
  csvrows=csv.reader(f)
  for line in frames(book):
   raw=line.encode();b=json.loads(line);r=ENGINE.validate(b);row=next(csvrows,None)
   if row is None or len(row)!=3 or any(not v.isdecimal()for v in row):raise ValueError('Nonuint64 lookup')
   i,w,p=map(int,row)
   if i!=n or b['id']!=n or p!=r['payout']or not 0<w<1<<64:raise ValueError('Public ID/payout/weight mismatch')
   if r['eventDigest']in seen:raise ValueError('Duplicate real outcome')
   seen.add(r['eventDigest']);rows.append(r);weights.append(w);n+=1;decoded.update(raw);events+=r['events'];largest=max(largest,len(raw))
   if n%10000==0:print('INDEPENDENT DEGEN REPLAY',n,flush=True)
  if next(csvrows,None)is not None:raise ValueError('Extra lookup rows')
 if n<100000 or n!=proof['records']or events!=proof['events']or largest!=proof['maximumRoundBytes']or largest>1<<20 or decoded.hexdigest()!=transport['decodedSha256']:raise ValueError('Public scan aggregate mismatch')
 if weights!=json.loads((stage/'weights.json').read_text()):raise ValueError('Public weight law drift')
 report=risk(rows,weights);rng=np.random.default_rng(20261216);prob=np.asarray(weights,dtype=float)/sum(weights);values=np.asarray([r['payout']for r in rows],dtype=float)/(100*1000);draws=20000000
 sample=float(rng.multinomial(draws,prob)@values/draws);se=math.sqrt(float(prob@((values-.961)**2))/draws);ci=[sample-1.96*se,sample+1.96*se];passed=ci[0]>=.959 and ci[1]<=.963
 report.update(status='PASS_NEW_MODE_BOOKS_LOCAL_NOT_STUDIO_ACCEPTED'if passed else'EXACT_MATH_PASS_STATISTICAL_SIGNOFF_PENDING',simulation={'method':'Fixed-seed multinomial selections of actual100k finite-LUT outcomes; not fresh gameplay MC','draws':draws,'seed':20261216,'sampleRtp':sample,'standardError':se,'approx95Interval':ci,'passed':passed},records=n,sha256=sha(book),lookupSha256=sha(lut),zstdFrames=1,decodedSha256=transport['decodedSha256'],maximumRoundBytes=largest,allPublicOutcomesIndependentlyMathematicallyReplayed=True,guaranteedStartingMultiplier=1000,onePaidSpin=True,noGuaranteedPayout=True,noBonusOrKeys=True,oldSevenModePayloadsModified=False,existingSevenPayloadsPresent=all(p['available']for p in json.loads((stage/'inputs/prior_availability.json').read_text()).values()),publicationAcceptance='NOT_UPLOADED_OR_STUDIO_ACCEPTED')
 dump(stage/'validation.json',report)
 print('VERIFIED DEGEN',json.dumps(report),flush=True)

def export(stage,destination):
 frozen(stage);check_fit(stage);r=json.loads((stage/'validation.json').read_text())
 if r['status']!='PASS_NEW_MODE_BOOKS_LOCAL_NOT_STUDIO_ACCEPTED' or not r['simulation']['passed']:raise ValueError('Verification incomplete')
 if destination.exists()and any(destination.iterdir()):raise ValueError('Never overwrite previous output')
 destination.mkdir(parents=True,exist_ok=True);books=destination/'new_mode';books.mkdir()
 for n in ('books_DEGEN.jsonl.zst','lookUpTable_DEGEN_0.csv'):
  src=stage/'publish_files'/n
  expected=r['sha256']if n.endswith('.zst')else r['lookupSha256']
  if sha(src)!=expected:raise ValueError('Validated bytes changed')
  os.link(src,books/n)
 shutil.copy2(stage/'publish_files/index.json',destination/'index-eight-modes.json')
 shutil.copy2(stage/'mode_definition.json',destination/'mode_definition.json')
 validation=destination/'validation';shutil.copytree(stage/'source_snapshot',validation/'source_snapshot',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 for n in ['validation.json','fit_report.json','fit_complete.json','source_manifest.json','production_plan.json','generation_complete.json','publication_complete.json']:shutil.copy2(stage/n,validation/n)
 shutil.copytree(stage/'inputs',validation/'inputs')
 for n in ['unit','generate','fit','publish','verify','package-check']:
  p=Path('/private/tmp/gates-degen-'+n+'.log')
  if p.exists():shutil.copy2(p,validation/p.name)
 (destination/'README.txt').write_text('''The Gates — NEW DEGEN BOOKS ONLY; no frontend/ZIP.

new_mode/:100,000 unique evaluated DEGEN rounds and matching positive integer CSV.
mode_definition.json: add this8th mode to the existing index.
index-eight-modes.json: candidate combined index; old seven filenames/costs unchanged.
Do not upload it as a complete self-contained package without the existing seven files.

1000x base-bet price; active1000x multiplier from spinStart, additive ordinary Gates
every3 winning cascades; one paid spin with all cascades, no Keys/Free Spins.
A1000x MULTIPLIER is guaranteed, NOT a1000x win. Blank rounds remain possible.
RTP96.1%; cap25,000x. All awards evaluated from the unchanged paying-symbol table.
No cosmetic relabeling, fake outcomes or post-evaluation payout edits.
Each book fully replayed during generation, publication and independent public scan.
Single Zstd frame,100k actual unique event paths, uint64 integer weights.
New-mode conservative risk defaults and measured statistics:validation/fit_report.json.
20M fixed-seed finite-LUT selections, not fresh gameplay Monte Carlo.

IMPORTANT
The previously delivered seven large book/CSV files are currently absent locally.
Their metadata/manifests remain, but absent files are NOT packaged or falsely certified.
Reuse/retrieve those unchanged accepted files before assembling the full8-mode upload.
This deliverable is the new mode's complete production books, not a replacement7-mode build.
Frontend integration is intentionally deferred: user requested BOOKS FIRST.
No Studio upload, remote acceptance or live-RGS certification performed.
''')
 dump(destination/'READY_NEW_MODE.json',{'status':'NEW_MODE_BOOKS_ONLY_LOCAL_VALIDATED','mode':'DEGEN','records':r['records'],'frontendIncluded':False,'fullEightModePackage':False,'previousSevenFilesRequired':True,'sha256':{str(p.relative_to(destination)):sha(p)for p in destination.rglob('*')if p.is_file()}})
 print('EXPORTED NEW MODE',books,flush=True)

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('phase',choices=['prepare','generate','fit','publish','verify','export']);p.add_argument('--stage',type=Path,required=True);p.add_argument('--engine-source',type=Path);p.add_argument('--previous-bundle',type=Path);p.add_argument('--count',type=int,default=100000);p.add_argument('--workers',type=int,default=6);p.add_argument('--destination',type=Path);a=p.parse_args();s=a.stage.resolve()
 if a.phase=='prepare':prepare(s,a.engine_source.resolve(),a.previous_bundle.resolve(),a.count)
 elif a.phase=='generate':generate(s,a.workers)
 elif a.phase=='fit':fit(s)
 elif a.phase=='publish':publish(s)
 elif a.phase=='verify':verify(s)
 else:export(s,a.destination.resolve())
