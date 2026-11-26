"""Resumable production support import: fully re-evaluate existing full-size books.
No pilot cloning. Every retained bonus RNG plan is unique within its tier.
"""
import argparse,concurrent.futures as futures,hashlib,io,itertools,json,multiprocessing as mp,os
from pathlib import Path
import shutil,sqlite3,sys,time
import zstandard as zstd

GROUPS=('zero','base','feature','normal','super','hidden')
SOURCES={'zero':[('BASE','zero'),('CHANCE','zero')],
 'base':[('BASE','base'),('CHANCE','base')],
 'feature':[('FEATURE','feature')],
 'normal':[('BASE','normal'),('CHANCE','normal'),('BONUS','normal')],
 'super':[('BASE','super'),('CHANCE','super'),('SUPER','super')],
 'hidden':[('BASE','hidden'),('CHANCE','hidden')]}
ENGINE=None;STAGE=None

def sha(p):
 h=hashlib.sha256()
 with p.open('rb')as f:
  for b in iter(lambda:f.read(8<<20),b''):h.update(b)
 return h.hexdigest()

def dump(p,obj):
 p.parent.mkdir(parents=True,exist_ok=True);temp=p.with_suffix(p.suffix+'.tmp');temp.write_text(json.dumps(obj,indent=2)+'\n');os.replace(temp,p)

def initialize(stage):
 global ENGINE,STAGE
 STAGE=Path(stage);sys.path.insert(0,str(STAGE/'source_snapshot'))
 import run
 ENGINE=run
 from super_duration import install_fitter_policy
 install_fitter_policy()

def process_chunk(job):
 group,source_index,chunk_index,rows=job
 folder=STAGE/'chunks'/group;folder.mkdir(parents=True,exist_ok=True)
 key=f'{source_index:02d}-{chunk_index:07d}';done=folder/(key+'.done.json')
 input_hash=hashlib.sha256(b''.join(line for _,line in rows)).hexdigest()
 if done.exists():
  proof=json.loads(done.read_text())
  if proof['inputHash']!=input_hash:raise ValueError('Resume input chunk changed')
  for name,h in proof['hashes'].items():
   if sha(folder/name)!=h:raise ValueError('Resume output chunk changed')
  return str(done)
 from super_duration import allowed
 tier=group in ('normal','super','hidden')
 canonical=folder/(key+'.jsonl.zst');variant=folder/(key+'.feature.jsonl.zst');metadata=[];rejected={}
 with canonical.open('wb')as raw,zstd.ZstdCompressor(level=6).stream_writer(raw)as out:
  vf=variant.open('wb')if tier else None
  vo=zstd.ZstdCompressor(level=6).stream_writer(vf)if vf else None
  try:
   for source_row,line in rows:
    b=json.loads(line)
    if group=='feature'and b.get('triggerTier')is not None:
     rejected['notFeatureCore']=rejected.get('notFeatureCore',0)+1;continue
    if group in ('base','zero')and b.get('triggerTier')is not None:raise ValueError('Ordinary source unexpectedly contains bonus')
    if tier and b.get('triggerTier')!=group:raise ValueError('Source tier mismatch')
    if group=='base'and b['payoutMultiplier']==2_500_000:
     rejected['baseMaximum']=rejected.get('baseMaximum',0)+1;continue
    if tier and 2_490_000<b['payoutMultiplier']<2_500_000:
     rejected['entryHeadroom']=rejected.get('entryHeadroom',0)+1;continue
    if group=='super':
     end=next((e for e in b['events']if e['type']=='freeSpinEnd'),None)
     if end and end['spinsPlayed']>=30 and b['freeGameWins']<500:
      rejected['unsafeSuper']=rejected.get('unsafeSuper',0)+1;continue
    ENGINE.validate_book(b)
    uid=source_index*1_000_000_000+source_row
    b['events']=__import__('artifacts').canonical_events(b['events'])
    b['id']=b['poolId']=uid
    b['generation']={'mode':'FEATURE'if group=='feature'else'BASE','origin':source_index,'originRow':source_row,
      'sharedBonusId':uid if tier else None,'sharedBonusTier':group if tier else None}
    if tier:b['generation']['sharedPlanDigest']=ENGINE.bonus_plan_digest(b)
    r=ENGINE.summarize_book(b)
    if not allowed(r):rejected['unsafeSuper']=rejected.get('unsafeSuper',0)+1;continue
    if len(ENGINE.sdk_book_json(b).encode())>(1<<20)-4096:
     rejected['recordSize']=rejected.get('recordSize',0)+1;continue
    v=ENGINE.feature_variant(b,group,uid,20261126)if tier else None
    if v:
     ENGINE.validate_book(v)
     vr=ENGINE.summarize_book(v)
     if not allowed(vr):rejected['unsafeFeatureSuper']=rejected.get('unsafeFeatureSuper',0)+1;continue
     if len(ENGINE.sdk_book_json(v).encode())>(1<<20)-4096:
      rejected['featureRecordSize']=rejected.get('featureRecordSize',0)+1;continue
    else:vr=None
    row=len(metadata);out.write((json.dumps(b,separators=(',',':'))+'\n').encode())
    if v:vo.write((json.dumps(v,separators=(',',':'))+'\n').encode())
    metadata.append({'row':row,'uid':uid,'record':r,'featureRecord':vr,
      'unique':b['generation'].get('sharedPlanDigest',r['eventDigest'])})
  finally:
   if vo:vo.close()
   if vf and not vf.closed:vf.close()
 meta_path=folder/(key+'.metadata.json');meta_path.write_text(json.dumps(metadata,separators=(',',':')))
 files=[canonical,meta_path]+([variant]if tier else[])
 proof={'inputHash':input_hash,'group':group,'source':source_index,'chunk':chunk_index,'count':len(rows),
   'accepted':len(metadata),'rejected':rejected,'hashes':{p.name:sha(p)for p in files}}
 dump(done,proof);return str(done)

def frames(path):
 with path.open('rb')as raw,zstd.ZstdDecompressor().stream_reader(raw)as stream:
  yield from io.TextIOWrapper(stream)

def materialize(db,stage,group):
 target=stage/'pools'/f'{group}.jsonl.zst';meta=stage/'pools'/f'{group}.metadata.json'
 tier=group in ('normal','super','hidden');fpt=stage/'feature_tiers/pools'/f'{group}.jsonl.zst';fpm=fpt.with_name(group+'.metadata.json')
 target.parent.mkdir(parents=True,exist_ok=True);fpt.parent.mkdir(parents=True,exist_ok=True)
 chunks=db.execute('select chunk from selected where grp=? group by chunk order by min(seq)',(group,)).fetchall()
 out=target.open('wb');fpout=fpt.open('wb')if tier else None
 try:
  for (done_path,)in chunks:
   done=Path(done_path);proof=json.loads(done.read_text());key=done.name.removesuffix('.done.json')
   chosen={row for(row,)in db.execute('select rowno from selected where grp=? and chunk=?',(group,done_path))}
   for src,dest in [(done.parent/(key+'.jsonl.zst'),out)]+([(done.parent/(key+'.feature.jsonl.zst'),fpout)]if tier else[]):
    if len(chosen)==proof['accepted']:
     with src.open('rb')as f:shutil.copyfileobj(f,dest,8<<20)
    else:
     with zstd.ZstdCompressor(level=6).stream_writer(dest,closefd=False)as compressed:
      for i,line in enumerate(frames(src)):
       if i in chosen:compressed.write(line.encode())
 finally:
  out.close()
  if fpout:fpout.close()
 for path,column in [(meta,'meta')]+([(fpm,'featuremeta')]if tier else[]):
  with path.open('w')as f:
   f.write('[');first=True
   for (row,)in db.execute(f'select {column} from selected where grp=? order by seq',(group,)):
    if not first:f.write(',')
    f.write(row);first=False
   f.write(']\n')
 count=db.execute('select count(*)from selected where grp=?',(group,)).fetchone()[0]
 dump(stage/'checkpoints'/f'{group}.json',{'group':group,'records':count,'booksSha256':sha(target),'metadataSha256':sha(meta),'featureBooksSha256':sha(fpt)if tier else None,'featureMetadataSha256':sha(fpm)if tier else None})
 print(f'PREPARED {group}: {count:,}',flush=True)

def prepare(stage,source,engine_source,minimum,workers,chunk_size):
 stage.mkdir(parents=True,exist_ok=True)
 if not(stage/'source_snapshot').exists():
  shutil.copytree(engine_source,stage/'source_snapshot')
  for name in ['super_duration.py','mystery_extreme.py','production_prepare.py']:
   shutil.copyfile(Path(__file__).parent/name,stage/'source_snapshot'/name)
 plan={'minimumBooksPerMode':minimum,'poolCounts':{'zero':100000,'base':100000,'feature':100000,'normal':minimum,'super':minimum,'hidden':100000},
  'source':str(source),'engineSource':str(engine_source),'workers':workers,'seed':20261126,'status':'PREPARING_PRODUCTION_NOT_UPLOAD_READY'}
 plan['modeCounts']={'BASE':2*minimum+300000,'CHANCE':2*minimum+300000,'FEATURE':2*minimum+200000,
                    'BONUS':minimum,'SUPER':minimum,'MYSTERY':2*minimum+100000,'MYSTERY_EXTREME':2*minimum+100000}
 if(stage/'production_plan.json').exists():
  old=json.loads((stage/'production_plan.json').read_text())
  for k in ['minimumBooksPerMode','poolCounts','source','engineSource','seed']:
   if old[k]!=plan[k]:raise ValueError('Resume plan differs')
 dump(stage/'production_plan.json',plan)
 db=sqlite3.connect(stage/'support.sqlite');db.execute('pragma journal_mode=WAL')
 db.executescript('create table if not exists selected(seq integer primary key,grp text,uid integer,digest text,chunk text,rowno integer,meta text,featuremeta text,unique(grp,uid),unique(grp,digest));create table if not exists processed(grp text,chunk text,primary key(grp,chunk));create index if not exists idx_selected_group on selected(grp,seq);create index if not exists idx_selected_chunk on selected(grp,chunk);')
 ctx=mp.get_context('spawn')
 with futures.ProcessPoolExecutor(max_workers=workers,mp_context=ctx,initializer=initialize,initargs=(str(stage),))as pool:
  for group in GROUPS:
   target=plan['poolCounts'][group];marker=stage/'checkpoints'/f'{group}.json'
   if marker.exists():
    proof=json.loads(marker.read_text());assert proof['records']==target
    if sha(stage/'pools'/f'{group}.jsonl.zst')!=proof['booksSha256']:raise ValueError('Completed pool changed')
    if sha(stage/'pools'/f'{group}.metadata.json')!=proof['metadataSha256']:raise ValueError('Completed metadata changed')
    if proof['featureBooksSha256']:
     if sha(stage/'feature_tiers/pools'/f'{group}.jsonl.zst')!=proof['featureBooksSha256'] or sha(stage/'feature_tiers/pools'/f'{group}.metadata.json')!=proof['featureMetadataSha256']:raise ValueError('Completed Feature pool changed')
    print('REUSED completed '+group,flush=True);continue
   count=db.execute('select count(*)from selected where grp=?',(group,)).fetchone()[0]
   for si,(mode,source_group)in enumerate(SOURCES[group]):
    if count>=target:break
    path=source/f'mode_pools/{mode}/pools/{source_group}.jsonl.zst'
    if not path.is_file():raise FileNotFoundError(path)
    input_proof=stage/'inputs'/f'{group}-{si}.json';input_hash=sha(path)
    if input_proof.exists()and json.loads(input_proof.read_text())['sha256']!=input_hash:raise ValueError('Input production file changed')
    dump(input_proof,{'path':str(path),'sha256':input_hash,'bytes':path.stat().st_size})
    print(f'IMPORT {group}: {mode}/{source_group}; retained {count:,}/{target:,}',flush=True)
    lines=enumerate(frames(path));ci=0
    while count<target:
     if shutil.disk_usage(stage).free<15*1024**3:raise RuntimeError('Disk reserve reached; checkpoint retained, accepted libraries untouched')
     pending=[]
     for _ in range(workers*2):
      rows=[(n,line.encode())for n,line in itertools.islice(lines,chunk_size)]
      if not rows:break
      key=f'{si:02d}-{ci:07d}';done=stage/'chunks'/group/(key+'.done.json');ci+=1
      if db.execute('select 1 from processed where grp=?and chunk=?',(group,str(done))).fetchone():continue
      pending.append(pool.submit(process_chunk,(group,si,ci-1,rows)))
     if not pending:
      # No submissions may mean an already-checkpointed window, not EOF.
      if rows:continue
      break
     for future in pending:
      done=Path(future.result());proof=json.loads(done.read_text());key=done.name.removesuffix('.done.json')
      metadata=json.loads((done.parent/(key+'.metadata.json')).read_text())
      with db:
       for entry in metadata:
        if count>=target:break
        cursor=db.execute('insert or ignore into selected(grp,uid,digest,chunk,rowno,meta,featuremeta)values(?,?,?,?,?,?,?)',
          (group,entry['uid'],entry['unique'],str(done),entry['row'],json.dumps(entry['record'],separators=(',',':')),json.dumps(entry['featureRecord'],separators=(',',':'))if entry['featureRecord']else None))
        count+=cursor.rowcount
       db.execute('insert or ignore into processed values(?,?)',(group,str(done)))
     print(f'{group}: {count:,}/{target:,}',flush=True)
    if sha(path)!=input_hash:raise ValueError('Input changed during import')
   if count<target:raise RuntimeError(f'{group}: insufficient unique, safe source plans: {count}/{target}; never duplicate pilot records')
   materialize(db,stage,group)
 db.close();dump(stage/'prepared.json',{'status':'PRODUCTION_SUPPORT_PREPARED','modeCounts':plan['modeCounts'],'poolCounts':plan['poolCounts']})

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',type=Path,required=True);p.add_argument('--source',type=Path,required=True);p.add_argument('--engine-source',type=Path,required=True);p.add_argument('--minimum',type=int,default=500000);p.add_argument('--workers',type=int,default=6);p.add_argument('--chunk-size',type=int,default=128);a=p.parse_args()
 if a.minimum<500000:p.error('Full production minimum is 500000, never pilot expansion')
 prepare(a.stage.resolve(),a.source.resolve(),a.engine_source.resolve(),a.minimum,a.workers,a.chunk_size)
