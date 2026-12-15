"""Independent production serialization scan + exact law + fixed-seed LUT MC.
Every publication frame is decoded, checked independently, then hash-bound to the
assembled file. Mathematical replay is supplied by immutable preparation proofs;
publication's canonical event digest proves its math projection is unchanged.
This is not Studio acceptance or independent fresh gameplay Monte Carlo.
"""
import argparse,concurrent.futures as futures,csv,hashlib,io,itertools,json,math,multiprocessing as mp,pickle,re,sys
from fractions import Fraction as F
from pathlib import Path
import numpy as np
import zstandard as zstd
from production_profile import minimum_records
from production_repack import scan_single_frame
from production_finish import COSTS,GROUPS,sha,dump,frames,initialize,verify_prepared,check_fit


def scan_frame(done_path):
 done=Path(done_path);p=json.loads(done.read_text());frame=done.with_name(done.name.removesuffix('.done.json')+'.jsonl.zst')
 if sha(frame)!=p['compressedSha256']:raise ValueError('Publication frame hash mismatch')
 import symbol_participation
 cache=done.with_suffix('.scan.json');code=hashlib.sha256((sha(Path(__file__))+sha(Path(symbol_participation.__file__))).encode()).hexdigest()
 if cache.exists():
  previous=json.loads(cache.read_text())
  if previous['codeSha256']==code and previous['compressedSha256']==p['compressedSha256']:return str(cache)
 rows=[];symbol_rows=[];largest=events=0
 from symbol_participation import symbol_metrics
 for j,line in enumerate(frames(frame)):
  b=json.loads(line);identifier=p['start']+j;pay=b['payoutMultiplier'];es=b['events']
  if set(b)!={'id','events','payoutMultiplier','criteria','baseGameWins','freeGameWins'}:raise ValueError('SDK book field set mismatch')
  if type(b['id'])is not int or b['id']!=identifier or type(pay)is not int or not 0<=pay<=2500000:raise ValueError('ID or payout mismatch')
  if j>=len(p['payouts'])or pay!=p['payouts'][j]:raise ValueError('Frame payout proof mismatch')
  if F(str(b['baseGameWins']))*100+F(str(b['freeGameWins']))*100!=pay:raise ValueError('Payout split mismatch')
  if not es or es[-1]['type']!='finalWin'or es[-1]['amount']!=pay:raise ValueError('Final award mismatch')
  if any(e['index']!=i for i,e in enumerate(es)):raise ValueError('Event indices mismatch')
  triggers=[e for e in es if e['type']=='freeSpinTrigger'];ends=[e for e in es if e['type']=='freeSpinEnd'];selectors=[e for e in es if e['type']=='mysterySelect'];updates=[e for e in es if e['type']=='updateFreeSpin']
  if len(triggers)>1 or len(ends)!=len(triggers):raise ValueError('Invalid bonus envelope')
  tier=triggers[0]['tier']if triggers else None;spins=len(updates);bonus=F(str(b['freeGameWins']))
  if ends and(ends[0]['spinsPlayed']!=spins or ends[0]['amount']!=bonus*100):raise ValueError('Bonus counters mismatch')
  if not ends and(spins or bonus):raise ValueError('Unexpected bonus award')
  alias='MYSTERY'if p['mode']=='MYSTERY_EXTREME'else p['mode']
  source='mystery'if alias=='MYSTERY'else'buy'if alias in ('BONUS','SUPER')else'natural'
  if triggers and triggers[0]['source']!=source:raise ValueError('Bonus source mismatch')
  if alias=='MYSTERY':
   if not triggers or len(selectors)!=1 or any(selectors[0][k]!=triggers[0][k]for k in ('tier','scatterCount','positions')):raise ValueError('Mystery selector mismatch')
  elif selectors:raise ValueError('Unexpected selector')
  if tier=='super'and spins>=30 and bonus<500:raise ValueError('Super30 below500x')
  size=len(line.encode());largest=max(largest,size);events+=len(es)
  if size>1<<20:raise ValueError('Round exceeds1MiB')
  rows.append([identifier,pay,tier,spins,str(bonus)]);symbol_rows.append(symbol_metrics(es))
 if len(rows)!=p['records']or events!=p['events']or largest!=p['maximumRoundBytes']:raise ValueError('Frame statistics mismatch')
 dump(cache,{'compressedSha256':p['compressedSha256'],'codeSha256':code,'rows':rows,'symbolMetrics':symbol_rows,'events':events,'maximumRoundBytes':largest})
 return str(cache)


def validate(stage,workers=6,draws=20000000,qualification=False):
 if json.loads((stage/'production_plan.json').read_text()).get('mysteryEntryPolicy'):
  from build_mystery_entry import verify as corrected_verify
  return corrected_verify(stage,workers)
 initialize(stage);verify_prepared(stage);check_fit(stage)
 from math_targets import LOOKUP_SCALE
 from max_win_policy import expected_mode_max_probabilities,TIER_MAX_PROBABILITY
 from mystery_extreme import MIX
 plan=json.loads((stage/'production_plan.json').read_text());index=json.loads((stage/'publish_files/index.json').read_text())
 if list(COSTS)!=[x['name']for x in index['modes']]:raise ValueError('Wrong seven-mode index')
 config=json.loads((stage/'configs/config.json').read_text());shelves={x['name']:x for x in config['bookShelfConfig']}
 fe_file=stage/'configs'/config['frontendConfig']['file'];fe=json.loads(fe_file.read_text())
 if sha(fe_file)!=config['frontendConfig']['sha256']or set(shelves)!=set(COSTS)or set(fe['betModes'])!=set(COSTS):raise ValueError('Config mismatch')
 if sha(stage/'forces'/config['standardForceFile']['file'])!=config['standardForceFile']['sha256']:raise ValueError('Force hash mismatch')
 if not qualification:
  minimum_records(plan)
  if plan.get('qualificationOnly'):raise ValueError('Pilot is never production')
 result={'status':'QUALIFICATION_ONLY'if qualification else'PASS_LOCAL_UPLOAD_FORMAT_AND_EXACT_MATH','model':plan.get('modelVersion','the-gates-production-7-super30-20261126'),'officialFormatSpec':'https://stake-engine.com/docs/math/math-file-format','publicationAcceptance':'NOT_UPLOADED_OR_STUDIO_ACCEPTED','mathematicalReplayCoverage':'All unique private canonical and Feature variants fully re-evaluated; exact canonical event digests checked for every published record. Independent complete serialization scan below.','drawsPerMode':draws,'seed':20261126,'simulationMethod':'Seeded multinomial of actual finite-LUT selections; not fresh gameplay generation','statisticalProductionSignoff':False,'modes':{},'warnings':[]}
 fit_duration=json.loads((stage/'fit_duration.json').read_text());rng=np.random.default_rng(20261126);shared=None;transport_cache={}
 with futures.ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('spawn'))as pool:
  for mode in index['modes']:
   name=mode['name'];cost=COSTS[name];shelf=shelves[name];book=stage/'publish_files'/mode['events'];lut=stage/'publish_files'/mode['weights'];proof=json.loads((stage/'published'/f'{name}.json').read_text())
   if mode['cost']!=cost or shelf['cost']!=cost or fe['betModes'][name]['cost']!=cost or fe['betModes'][name]['rtp']!=.961 or shelf['rtp']!=.961 or shelf['maxWin']!=25000:raise ValueError('Mode config contract mismatch')
   if not re.fullmatch('[A-Za-z0-9_-]{1,32}',name)or book.parent!=stage/'publish_files'or lut.parent!=stage/'publish_files':raise ValueError('Invalid index path/name')
   if mode['events']!=shelf['booksFile']['file']or mode['weights']!=shelf['tables'][0]['file']:raise ValueError('Config reference mismatch')
   bh=sha(book);lh=sha(lut)
   if book.stat().st_size>=(1<<32)-1 or bh!=proof['compressedSha256']or lh!=proof['lookupSha256']or bh!=shelf['booksFile']['sha256']or lh!=shelf['tables'][0]['sha256']:raise ValueError('Public file hash/size mismatch')
   if sha(stage/'forces'/shelf['forceFile']['file'])!=shelf['forceFile']['sha256']:raise ValueError('Mode force mismatch')
   original=proof.get('payloadReusedFrom',name);done_files=sorted((stage/'publication_chunks'/original).glob('*.done.json'))
   from collections import Counter
   symbol_counts={t:Counter() for t in ('normal','super','hidden')}
   n=total=moment=events=maximum=0;long_min=None;counts=[0,0,0,0];tier_weights={t:0 for t in ['normal','super','hidden']};weights=[];payouts=[];super_weights=[];decoded_hash=hashlib.sha256()
   # Bounded scheduling. No eager millions-of-task queue.
   with lut.open()as f:
    lookup=iter(csv.reader(f));it=iter(done_files)
    while True:
     batch=list(itertools.islice(it,workers*2))
     if not batch:break
     jobs=[pool.submit(scan_frame,str(p))for p in batch]
     for done,job in zip(batch,jobs):
      scan=json.loads(Path(job.result()).read_text());frame=done.with_name(done.name.removesuffix('.done.json')+'.jsonl.zst')
      with frame.open('rb')as raw,zstd.ZstdDecompressor().stream_reader(raw)as decoded:
       for block in iter(lambda:decoded.read(4<<20),b''):decoded_hash.update(block)
      events+=scan['events'];maximum=max(maximum,scan['maximumRoundBytes'])
      for row_index,(identifier,payout,tier,spins,bonus_string) in enumerate(scan['rows']):
       row=next(lookup,None)
       if row is None or len(row)!=3 or any(not re.fullmatch('[0-9]+',v)for v in row):raise ValueError('Non-uint64 plain CSV')
       i,w,p=map(int,row)
       if i!=n or identifier!=n or p!=payout or not 0<w<1<<64 or p>=1<<64:raise ValueError('LUT/book row mismatch')
       bonus=F(bonus_string);weights.append(w);payouts.append(p);total+=w;moment+=w*p;n+=1
       if tier:
        tier_weights[tier]+=w
        metrics=scan['symbolMetrics'][row_index]
        if metrics.get('tier')!=tier:raise ValueError('Scanned symbol tier mismatch')
        symbol_counts[tier].update({k:v*w for k,v in metrics.items() if k!='tier'})
       if tier=='super':
        super_weights.append(w);counts[0]+=w
        if spins>=30:counts[1]+=w;long_min=bonus if long_min is None else min(long_min,bonus)
        if spins>=20:
         counts[2]+=w
         if bonus>=300:counts[3]+=w
     print(f'SCAN {name}: {n:,}/{plan["modeCounts"][name]:,}',flush=True)
    if next(lookup,None)is not None:raise ValueError('Extra lookup rows')
   if bh not in transport_cache:transport_cache[bh]=scan_single_frame(book)
   transport=transport_cache[bh]
   if transport['decodedSha256']!=decoded_hash.hexdigest()or transport['records']!=n:raise ValueError('Scanned frame bytes differ from single-frame public file')
   if transport['decodedSha256']!=proof['decodedSha256']or transport['decodedBytes']!=proof['decodedBytes']:raise ValueError('Publication transport proof differs')
   if total!=LOOKUP_SCALE or total>=1<<64 or n!=plan['modeCounts'][name]or n!=shelf['bookLength']or n!=proof['records']:raise ValueError('Record count/total mismatch')
   if counts!=proof['superCounts']or(str(long_min)if long_min is not None else None)!=(str(F(str(proof['minimumLongBonusX'])))if proof['minimumLongBonusX']is not None else None):raise ValueError('Independent Super count/minimum mismatch')
   exact=F(moment,total*100*cost)
   if abs(exact-F(961,1000))>F(1,100000000)or str(exact)!=proof['exactRtp']:raise ValueError('Independent exact RTP mismatch')
   if counts[0]:
    p30=F(counts[1],counts[0]);recoup=F(counts[3],counts[2])
    if p30>F(1,100)or recoup<F(4,5)or long_min<500:raise ValueError('Super policy failed independent scan')
    if str(p30)!=fit_duration[name]['longProbabilityExact']:raise ValueError('Fit/published Super drift')
    # All routes preserve the exact canonical Super law, not just equal summaries.
    divisor=math.gcd(*super_weights);law=[w//divisor for w in super_weights]
    if shared is None:shared=law
    elif law!=shared:raise ValueError('Conditional Super weight law differs')
   else:p30=recoup=None
   if name.startswith('MYSTERY'):
    mix=MIX if name=='MYSTERY_EXTREME'else{'normal':F(65,100),'super':F(30,100),'hidden':F(5,100)}
    if any(F(tier_weights[t],total)!=mix[t]for t in mix):raise ValueError('Mystery mix mismatch')
   max_probability=F(sum(w for w,p in zip(weights,payouts)if p==2500000),total)
   expected_max=sum(MIX[t]*TIER_MAX_PROBABILITY[t]for t in MIX)if name=='MYSTERY_EXTREME'else expected_mode_max_probabilities()[name]
   if max_probability!=expected_max:raise ValueError('Max probability mismatch')
   payout_md5=hashlib.md5(pickle.dumps(payouts)).hexdigest()
   if payout_md5!=proof['payoutSequencePickleMd5']:raise ValueError('Payout order digest mismatch')
   probability=np.asarray(weights,dtype=np.float64)/total;values=np.asarray(payouts,dtype=np.float64)/(100*cost);sample_counts=rng.multinomial(draws,probability);sample=float(sample_counts@values/draws);theory=float(exact);se=math.sqrt(float(probability@((values-theory)**2))/draws);ci=[sample-1.96*se,sample+1.96*se];tolerance=.002;converged=ci[0]>=.961-tolerance and ci[1]<=.961+tolerance
   warning=[]
   if not converged:warning.append(f'{draws:,} finite-LUT selections/mode: CI not fully inside RTP ±0.2 percentage points; exact finite law passes, statistical production signoff withheld')
   if se and abs(sample-theory)>1.96*se:warning.append('95% interval excludes exact law; seed retained, no seed shopping')
   for w in warning:result['warnings'].append(name+': '+w)
   result['modes'][name]={'records':n,'compressedBytes':book.stat().st_size,'sha256':bh,'lookupSha256':lh,'exactRtp':str(exact),'rtp':theory,'minimum30PlusBonusX':float(long_min)if long_min is not None else None,'probability30PlusGivenSuper':str(p30)if p30 is not None else None,'recoupProbabilityGiven20PlusSuper':str(recoup)if recoup is not None else None,'maximumRoundBytes':maximum,'zstdFrames':1,'decodedSha256':transport['decodedSha256'],'decodedBytes':transport['decodedBytes'],'independentSerializationScan':True,'fullMathProjectionDigestMatch':True,'superSharedWeightLawIdentical':bool(counts[0]),'simulation':{'draws':draws,'sampleRtp':sample,'standardError':se,'approx95Interval':ci,'tolerance':tolerance,'statisticalConvergencePassed':converged},'warnings':warning}
   if plan.get('symbolParticipationPolicy'):
    from symbol_participation import check as check_symbols
    result['modes'][name]['symbolParticipation']=check_symbols([({'triggerTier':t,'symbolMetrics':{'tier':t,**dict(c)}},1) for t,c in symbol_counts.items() if c['bonuses']])
   dump(stage/'configs'/f'books_{name}.verification.json',{'file_hash':bh,'num_entries':n,'payout_hash':payout_md5,'num_events':events})
   print(f'VERIFIED {name}: {n:,} records, exact RTP {theory:.12%}; Super30 {p30}',flush=True)
 result['statisticalProductionSignoff']=all(v['simulation']['statisticalConvergencePassed']for v in result['modes'].values())
 dump(stage/'configs/production_validation.json',result)
 return result

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',type=Path,required=True);p.add_argument('--workers',type=int,default=6);p.add_argument('--draws',type=int,default=20000000);p.add_argument('--qualification',action='store_true');a=p.parse_args()
 if a.draws<20000000 and not a.qualification:p.error('Production requires >=20M finite-LUT selections/mode')
 validate(a.stage.resolve(),a.workers,a.draws,a.qualification)
