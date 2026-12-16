"""Regenerate bounded shared bonus plans; exact existing RTP/payout contracts.
No post-selection steering, fake payout edits or implicit old-package replacement.
"""
import argparse,concurrent.futures as futures,gc,hashlib,io,itertools,json,multiprocessing as mp,os,shutil,sys
from pathlib import Path
from fractions import Fraction as F
import zstandard as zstd
COUNTS={'zero':20000,'base':20000,'feature':20000,'normal':100000,'super':100000,'hidden':20000}
MODE_COUNTS={'BASE':260000,'CHANCE':260000,'FEATURE':240000,'BONUS':100000,'SUPER':100000,'MYSTERY':220000,'MYSTERY_EXTREME':140000,'DEGEN':100000}
COSTS={'BASE':1,'CHANCE':2,'FEATURE':20,'BONUS':100,'SUPER':300,'MYSTERY':400,'MYSTERY_EXTREME':400,'DEGEN':1000}
MODEL='the-gates-hard-bonus-density-20261216';SEED=20261216
ROOT=Path(__file__).parent;STAGE=ENGINE=None

def sha(p):
 with Path(p).open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def dump(p,v):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n');os.replace(t,p)
def frames(p):
 with p.open('rb')as raw,zstd.ZstdDecompressor().stream_reader(raw)as s:yield from io.TextIOWrapper(s)
def initialize(stage):
 global STAGE,ENGINE
 STAGE=Path(stage);sys.path.insert(0,str(STAGE/'source_snapshot'))
 from symbol_proposal import install
 install()
 from bonus_density import install_generation,install_fitter
 install_generation()
 from super_duration import install_fitter_policy
 install_fitter_policy()
 from symbol_participation import install_fitter_policy as symbols
 symbols();install_fitter()
 import run
 ENGINE=run

def frozen(stage):
 p=json.loads((stage/'source_manifest.json').read_text())
 for n,h in p['hashes'].items():
  if sha(stage/n)!=h:raise ValueError('Frozen density source changed:'+n)
 return p

def prepare(stage,source):
 if(stage/'production_plan.json').exists():frozen(stage);return
 stage.mkdir(parents=True,exist_ok=True);shutil.copytree(source,stage/'source_snapshot',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 for n in['bonus_density.py','build_bonus_density.py','test_bonus_density.py','mystery_entry.py','mystery_extreme.py']:
  shutil.copy2(ROOT/n,stage/'source_snapshot'/n)
 from bonus_density import POLICY
 dump(stage/'production_plan.json',{'modelVersion':MODEL,'poolCounts':COUNTS,'modeCounts':MODE_COUNTS,'minimumBooksPerMode':100000,'seed':SEED,'bonusDensityPolicy':POLICY,'scope':'New complete8-mode release because previous seven payloads absent; same existing per-mode costs, mixes, payout/max/tail policies. DEGEN payload reused unchanged.'})
 dump(stage/'source_manifest.json',{'hashes':{str(p.relative_to(stage)):sha(p)for p in(stage/'source_snapshot').iterdir()if p.is_file()}})

def chunk(job):
 group,start,count=job;folder=STAGE/'generation_chunks'/group;folder.mkdir(parents=True,exist_ok=True);done=folder/f'{start:08d}.done.json'
 if done.exists():
  p=json.loads(done.read_text())
  if p['records']!=count:raise ValueError('Chunk count changed')
  for n,h in p['hashes'].items():
   if sha(folder/n)!=h:raise ValueError('Generated density chunk changed')
  return str(done)
 from bonus_density import metrics
 from super_duration import allowed
 from symbol_participation import symbol_metrics
 from gates_math import seed_for
 tier=group in('normal','super','hidden');paths=[folder/f'{start:08d}.jsonl.zst']+([folder/f'{start:08d}.feature.jsonl.zst']if tier else[])
 metadata=[];rejected={};temp=[p.with_suffix('.tmp')for p in paths]
 import contextlib
 with contextlib.ExitStack()as stack:
  outputs=[stack.enter_context(zstd.ZstdCompressor(level=6).stream_writer(stack.enter_context(p.open('wb'))))for p in temp]
  for identifier in range(start,start+count):
   for attempt in range(1000):
    index=identifier if group not in('super','hidden')or identifier>=3 else identifier+1000010
    b=ENGINE.candidate((group,index,seed_for(SEED,'density',group,attempt)))
    b['id']=b['poolId']=identifier;b['generation']['sharedBonusId']=identifier if tier else None
    if tier and identifier not in(3,4)and b['payoutMultiplier']==2500000:continue
    try:
     dm=metrics(b['events']);r=ENGINE.summarize_book(b);r['densityMetrics']=dm;r['symbolMetrics']=symbol_metrics(b['events'])
     if not allowed(r):raise ValueError('Super30 below500')
     if len(ENGINE.sdk_book_json(b).encode())>(1<<20)-4096:raise ValueError('recordSize')
     v=ENGINE.feature_variant(b,group,identifier,SEED)if tier else None
     if v:
      ENGINE.validate_book(v);vr=ENGINE.summarize_book(v);vr['densityMetrics']=metrics(v['events']);vr['symbolMetrics']=symbol_metrics(v['events'])
      if not allowed(vr):raise ValueError('FeatureSuper30 below500')
      if len(ENGINE.sdk_book_json(v).encode())>(1<<20)-4096:raise ValueError('FeatureRecordSize')
     else:vr=None
    except (ValueError,RuntimeError) as e:
     if isinstance(e,RuntimeError)and not str(e).startswith('Cannot compile legal FEATURE entry'):raise
     key=str(e);rejected[key]=rejected.get(key,0)+1;continue
    metadata.append({'record':r,'featureRecord':vr})
    outputs[0].write((json.dumps(b,separators=(',',':'))+'\n').encode())
    if v:outputs[1].write((json.dumps(v,separators=(',',':'))+'\n').encode())
    break
   else:raise RuntimeError('No valid dense outcome '+str((group,identifier,rejected)))
 for t,p in zip(temp,paths):os.replace(t,p)
 mpth=folder/f'{start:08d}.metadata.json';dump(mpth,metadata)
 dump(done,{'group':group,'start':start,'records':count,'rejections':rejected,'hashes':{p.name:sha(p)for p in paths+[mpth]},'allCanonicalAndFeatureReplayed':True})
 print('GENERATED',group,start+count,flush=True);return str(done)

def materialize(stage,group):
 cp=stage/'checkpoints'/f'{group}.json'
 if cp.exists():
  p=json.loads(cp.read_text())
  for n,h in p['hashes'].items():
   if sha(stage/n)!=h:raise ValueError('Assembled support changed')
  return
 tier=group in('normal','super','hidden');done_files=sorted((stage/'generation_chunks'/group).glob('*.done.json'));ms=[];fm=[];seen=set();count=0
 outs=[stage/f'pools/{group}.jsonl.zst']+([stage/f'feature_tiers/pools/{group}.jsonl.zst']if tier else[])
 for out in outs:out.parent.mkdir(parents=True,exist_ok=True)
 import contextlib
 with contextlib.ExitStack()as stack:
  streams=[stack.enter_context(p.open('wb'))for p in outs]
  for done in done_files:
   p=json.loads(done.read_text())
   if p['start']!=count:raise ValueError('Generation chunk gap')
   for n,h in p['hashes'].items():
    if sha(done.parent/n)!=h:raise ValueError('Generation chunk hash changed')
   rows=json.loads(done.with_name(done.name.replace('.done.json','.metadata.json')).read_text())
   for row in rows:
    r=row['record'];digest=r['generation'].get('sharedPlanDigest')or r['eventDigest']
    if r['poolId']!=count or digest in seen:raise ValueError('Duplicate/noncontiguous plan')
    seen.add(digest);ms.append(r)
    if tier:fm.append(row['featureRecord'])
    count+=1
   source=[done.with_name(done.name.replace('.done.json','.jsonl.zst'))]+([done.with_name(done.name.replace('.done.json','.feature.jsonl.zst'))]if tier else[])
   for p,out in zip(source,streams):
    with p.open('rb')as f:shutil.copyfileobj(f,out,8<<20)
 if count!=COUNTS[group]:raise ValueError('Incomplete actual support')
 mpth=stage/f'pools/{group}.metadata.json';dump(mpth,ms);paths=outs+[mpth]
 if tier:p=stage/f'feature_tiers/pools/{group}.metadata.json';dump(p,fm);paths.append(p)
 dump(cp,{'records':count,'uniquePlans':len(seen),'hashes':{str(p.relative_to(stage)):sha(p)for p in paths}})
 print('ASSEMBLED',group,count,flush=True)

def generate(stage,workers,pilot=False):
 initialize(stage);frozen(stage)
 jobs=[(g,i,min(100,COUNTS[g]-i))for g in COUNTS for i in range(0,(min(COUNTS[g],1000)if pilot else COUNTS[g]),100)]
 with futures.ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('spawn'),initializer=initialize,initargs=(str(stage),))as pool:
  for _ in pool.map(chunk,jobs,chunksize=1):pass
 if not pilot:
  for g in COUNTS:materialize(stage,g)
  dump(stage/'generation_complete.json',{'poolCounts':COUNTS,'allOutcomesAndFeatureVariantsReplayed':True,'checkpoints':{g:sha(stage/f'checkpoints/{g}.json')for g in COUNTS}})

def support(stage):
 for group in COUNTS:
  cp=json.loads((stage/f'checkpoints/{group}.json').read_text())
  for n,h in cp['hashes'].items():
   if sha(stage/n)!=h:raise ValueError('Evaluated support changed:'+n)

def fit(stage):
 initialize(stage);frozen(stage);support(stage)
 if(stage/'fit_complete.json').exists():check_fit(stage);return
 import capped_feasibility,production_solver
 capped_feasibility.solve_capped=production_solver.solve_capped
 from math_targets import LOOKUP_SCALE,TIER_POOL_SCALE,TIER_TARGET_MEANS,MODE_GROUP_WEIGHTS,MYSTERY_TAIL_5000_TARGET,MYSTERY_TAIL_10000_TARGET,MYSTERY_TAIL_20000_TARGET,MYSTERY_CVAR_001_LIMIT_X
 from max_win_policy import TIER_MAX_PROBABILITY,check_max_policy
 from symbol_participation import check as symbols
 from super_duration import verify as duration
 from bonus_density import verify as density
 from mystery_extreme import MIX,hidden_mean,verify_law,integer_scale
 pools={g:json.loads((stage/f'pools/{g}.metadata.json').read_text())for g in COUNTS};fp={g:json.loads((stage/f'feature_tiers/pools/{g}.metadata.json').read_text())for g in('normal','super','hidden')};fp['feature']=pools['feature']
 # Cache checked deterministic individual fits; same metadata, policy and target only.
 cache=stage/'fit_cache';cache.mkdir(exist_ok=True);labels={id(r):g for g,r in pools.items()};original=ENGINE.fit_gate_weights
 def cached(records,total,mean,**kwargs):
  g=labels[id(records)];key=hashlib.sha256(json.dumps({'group':g,'metadataHash':sha(stage/f'pools/{g}.metadata.json'),'policy':sha(stage/'source_snapshot/bonus_density.py'),'mean':str(mean),'kwargs':str(kwargs)},sort_keys=True).encode()).hexdigest();p=cache/(key+'.json')
  if p.exists():
   v=json.loads(p.read_text());w=v['weights'];report=v['report']
   if len(w)!=len(records)or sum(w)!=total or min(w)<1 or abs(F(sum(r['payoutMultiplier']*a for r,a in zip(records,w)),100*total)-mean)>F(1,100000000):raise ValueError('Fit cache invalid')
   print('REUSED FIT',g,str(mean),flush=True)
  else:
   w,report=original(records,total,mean,**kwargs);dump(p,{'weights':w,'report':report})
  return w,report
 ENGINE.fit_gate_weights=cached
 weights,diagnostics=ENGINE.fit_shared(pools,fp);equality=ENGINE.equality_report(pools,fp,weights)
 sw=integer_scale(weights['SUPER']['super'],TIER_POOL_SCALE);sm=F(sum(r['payoutMultiplier']*w for r,w in zip(pools['super'],sw)),100*TIER_POOL_SCALE)
 extra=[]
 for threshold,limit in[(500000,MYSTERY_TAIL_5000_TARGET),(1000000,MYSTERY_TAIL_10000_TARGET),(2000000,MYSTERY_TAIL_20000_TARGET)]:
  other=MIX['super']*F(sum(w for r,w in zip(pools['super'],sw)if r['payoutMultiplier']>=threshold),TIER_POOL_SCALE);extra.append(('tail',threshold,(limit-other)/MIX['hidden']))
 eta=18000;other=MIX['super']*F(sum(max(0,r['payoutMultiplier']-eta*100)*w for r,w in zip(pools['super'],sw)),100*TIER_POOL_SCALE);extra.append(('excess',eta,((MYSTERY_CVAR_001_LIMIT_X-eta)/1000-other)/MIX['hidden']))
 hw,hreport=cached(pools['hidden'],TIER_POOL_SCALE,hidden_mean(sm),atom_cap=F(1,100),max_probability=TIER_MAX_PROBABILITY['hidden'],extra_constraints=extra)
 weights['MYSTERY_EXTREME']={'none':[int(LOOKUP_SCALE*MIX['none']/20000)]*20000,'super':integer_scale(sw,int(LOOKUP_SCALE*MIX['super'])),'hidden':integer_scale(hw,int(LOOKUP_SCALE*MIX['hidden']))}
 from mystery_entry import compile_none
 none=ENGINE.summarize_book(compile_none(0));none['symbolMetrics']={};none['densityMetrics']={}
 reports={}
 for mode in list(COSTS)[:-1]:
  gs=list(MODE_GROUP_WEIGHTS[mode])if mode!='MYSTERY_EXTREME'else['none','super','hidden'];rs=fp if mode=='FEATURE'else pools
  rows=[(none,w)for w in weights[mode]['none']]if mode=='MYSTERY_EXTREME'else[]
  rows +=[(r,w)for g in gs if g!='none'for r,w in zip(rs[g],weights[mode][g])]
  report=ENGINE.mode_report('MYSTERY'if mode=='MYSTERY_EXTREME'else mode,rows);report['density']=density(rows);report['superDuration']=duration(rows,mode);report['symbolParticipation']=symbols(rows)
  if mode=='MYSTERY_EXTREME':report['law']=verify_law(rows,LOOKUP_SCALE)
  else:check_max_policy(mode,[r for r,w in rows],[w for r,w in rows])
  reports[mode]=report
  for g,w in weights[mode].items():dump(stage/f'weights/{mode}.{g}.json',w)
  print('FIT PASS',mode,report['weightedRtp'],report['density'],flush=True)
 dump(stage/'fit_reports.json',reports);dump(stage/'fit_diagnostics.json',{'original':diagnostics,'ExtremeHidden':hreport});dump(stage/'shared_plan_law.json',equality)
 paths=list((stage/'weights').glob('*.json'))+[stage/'fit_reports.json',stage/'fit_diagnostics.json',stage/'shared_plan_law.json',stage/'source_manifest.json',stage/'generation_complete.json']
 dump(stage/'fit_complete.json',{'hashes':{str(p.relative_to(stage)):sha(p)for p in paths},'status':'DENSITY_FIT_PASS_PENDING_PUBLICATION'})

def check_fit(stage):
 p=json.loads((stage/'fit_complete.json').read_text())
 for n,h in p['hashes'].items():
  if sha(stage/n)!=h:raise ValueError('Completed fit changed:'+n)
 return p

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('phase',choices=['prepare','generate','fit']);p.add_argument('--stage',type=Path,required=True);p.add_argument('--source',type=Path);p.add_argument('--workers',type=int,default=6);p.add_argument('--pilot',action='store_true');a=p.parse_args();s=a.stage.resolve()
 if a.phase=='prepare':prepare(s,a.source.resolve())
 elif a.phase=='generate':generate(s,a.workers,a.pilot)
 else:fit(s)
