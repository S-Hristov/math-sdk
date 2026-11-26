"""Independent published-package gate for Super duration, all modes and configs."""
import argparse,csv,hashlib,json,math,sys
from fractions import Fraction as F
from pathlib import Path
from super_duration import install_fitter_policy,verify as verify_duration,POLICY_VERSION


def sha(p):
 h=hashlib.sha256()
 with p.open('rb')as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()


def validate(library,full_replay=False,draws=20_000_000,seed=20261126):
 sys.path.insert(0,str(library/'source_snapshot'))
 install_fitter_policy()
 from artifacts import mode_report
 from book_storage import jsonl_reader
 from experience import experience
 from reward_contract import reward_metrics
 from scatter_policy import scatter_metrics
 from buildup import entry_gates
 from shared_bonus import bonus_plan_digest
 from validate_gates_artifacts import validate_book
 from math_targets import MODE_COSTS,MODE_GROUP_WEIGHTS
 from max_win_policy import check_max_policy,TIER_MAX_PROBABILITY
 from mystery_extreme import verify_law,MIX
 import numpy as np
 index=json.loads((library/'publish_files/index.json').read_text())['modes']
 expected={**MODE_COSTS,'MYSTERY_EXTREME':400}
 if [m['name']for m in index]!=list(expected):raise ValueError('Wrong seven-mode index')
 config=json.loads((library/'configs/config.json').read_text());shelves={m['name']:m for m in config['bookShelfConfig']}
 if set(shelves)!=set(expected):raise ValueError('Bookshelf mode list mismatch')
 fe_file=library/'configs'/config['frontendConfig']['file'];fe=json.loads(fe_file.read_text())
 if sha(fe_file)!=config['frontendConfig']['sha256']:raise ValueError('Frontend config hash mismatch')
 if fe['theGates']['superDurationPolicy']['version']!=POLICY_VERSION:raise ValueError('Wrong Super policy config')
 if sha(library/'forces'/config['standardForceFile']['file'])!=config['standardForceFile']['sha256']:raise ValueError('Standard force hash mismatch')
 result={'status':'PASS_LOCAL_CANDIDATE_NOT_PRODUCTION_APPROVED','fullIndependentEventReplay':full_replay,'seed':seed,'modes':{},'drawsPerMode':draws,'simulationMethod':'seeded multinomial counts of finite published-LUT selections; not fresh gameplay generation','platformAcceptance':'not tested','quarterUnitCompatibility':'not cleared','simulationWarnings':[]}
 rng=np.random.default_rng(seed);super_law=None;super_digests=None
 for mode in index:
  name=mode['name'];cost=expected[name];shelf=shelves[name]
  if mode['cost']!=shelf['cost']or mode['cost']!=cost or fe['betModes'][name]['cost']!=cost:raise ValueError('Mode cost mismatch')
  if fe['betModes'][name]['rtp']!=.961 or shelf['rtp']!=.961:raise ValueError('Configured RTP mismatch')
  if shelf['booksFile']['file']!=mode['events']or shelf['tables'][0]['file']!=mode['weights']:raise ValueError('Index/config reference mismatch')
  book_path=library/'publish_files'/mode['events'];lut_path=library/'publish_files'/mode['weights']
  if sha(book_path)!=shelf['booksFile']['sha256']or sha(lut_path)!=shelf['tables'][0]['sha256']:raise ValueError('Artifact hash mismatch')
  if sha(library/'forces'/shelf['forceFile']['file'])!=shelf['forceFile']['sha256']:raise ValueError('Force hash mismatch')
  lut=[tuple(map(int,r))for r in csv.reader(lut_path.open())]
  if len(lut)!=shelf['bookLength']:raise ValueError('Configured book count mismatch')
  rows=[];digest=[];sw=[];largest=0;n=0
  with jsonl_reader(book_path)as stream:
   for line in stream:
    if n>=len(lut):raise ValueError('Extra published book')
    b=json.loads(line);i,w,p=lut[n]
    if i!=n or b['id']!=i or p!=b['payoutMultiplier']or w<=0:raise ValueError('Book/lookup ID/payout/weight mismatch')
    if full_replay:validate_book(b,'MYSTERY'if name=='MYSTERY_EXTREME'else name)
    events=b['events'];trigger=next((e for e in events if e['type']=='freeSpinTrigger'),None);end=next((e for e in events if e['type']=='freeSpinEnd'),None)
    tier=trigger['tier']if trigger else None
    exp=experience(events)
    if end and (exp['freeSpins']!=end['spinsPlayed']or F(str(b['freeGameWins']))*100!=end['amount']):raise ValueError('Bonus counters/payout mismatch')
    if events[-1]['type']!='finalWin'or events[-1]['amount']!=p:raise ValueError('Final payout mismatch')
    r={'payoutMultiplier':p,'baseGameWins':b['baseGameWins'],'freeGameWins':b['freeGameWins'],'triggerTier':tier,
       'experience':exp,'rewardMetrics':reward_metrics(events),'scatterMetrics':scatter_metrics(events),'scatterNatural':name in ('BASE','CHANCE'),
       'featureEntryGates':entry_gates(events)if name=='FEATURE'else None,
       'gates':sum(e['type']=='gateOpen'for e in events),'cascades':sum(e['type']=='cascadeWin'for e in events),
       'has1000Reward':any(e['type']=='gateReward'and e['reward']['kind']=='addMultiplier'and e['reward']['value']==1000 for e in events)}
    rows.append((r,w))
    if tier=='super':
     sw.append(w);digest.append(bonus_plan_digest(b))
     if name=='FEATURE'and p==2500000:digest[-1]=None # private prefix proof covers cap clipping
    largest=max(largest,len(line.encode()))
    if largest>1024**2:raise ValueError('Book exceeds 1MiB')
    n+=1
  if n!=len(lut):raise ValueError('Truncated books')
  report=mode_report('MYSTERY'if name=='MYSTERY_EXTREME'else name,rows)
  duration=verify_duration(rows,name)
  total=sum(w for _,w in rows);exact=F(sum(r['payoutMultiplier']*w for r,w in rows),total*100*cost)
  if abs(exact-F(961,1000))>F(1,100000000):raise ValueError('Serialized RTP drift')
  if name=='MYSTERY_EXTREME':
   verify_law(rows,total)
   expected_max=sum(MIX[t]*TIER_MAX_PROBABILITY[t]for t in MIX)
   actual_max=F(sum(w for r,w in rows if r['payoutMultiplier']==2500000),total)
   if actual_max!=expected_max:raise ValueError('Extreme max-win mass drift')
  else:check_max_policy(name,[r for r,w in rows],[w for r,w in rows])
  if sw:
   current=[F(w,sum(sw))for w in sw]
   if super_law is None:super_law=current;super_digests=digest
   elif current!=super_law:raise ValueError(name+': conditional Super plan probabilities differ')
   if any(b is not None and a!=b for a,b in zip(super_digests,digest)):raise ValueError(name+': published Super RNG plan differs')
   if len(digest)!=len(super_digests):raise ValueError('Super plan coverage mismatch')
  probabilities=np.asarray([w/total for _,w in rows]);values=np.asarray([r['payoutMultiplier']/100/cost for r,w in rows])
  counts=rng.multinomial(draws,probabilities);sample=float(counts@values/draws);theory=float(exact)
  se=math.sqrt(float(probabilities@((values-theory)**2))/draws)
  minimum=min((r['freeGameWins']for r,w in rows if r['triggerTier']=='super'and r['experience']['freeSpins']>=30),default=None)
  result['modes'][name]={'books':n,'exactRtp':str(exact),'weightedRtp':theory,'duration':duration,'minimum30PlusBonusX':minimum,
     'largestRoundBytes':largest,'cvar001x':report['cvar001x'],'allExistingRewardExperienceRiskChecks':'passed under explicit Super-only odds revision',
     'conditionalSuperLawSameAcrossRoutes':bool(sw),'simulation':{'draws':draws,'sampleRtp':sample,'standardError':se,'approx95Interval':[sample-1.96*se,sample+1.96*se],'zVsExact':(sample-theory)/se if se else 0}}
  if se and abs((sample-theory)/se)>1.96:
   result['simulationWarnings'].append(name+': 95% sampling interval excludes exact law; finite-LUT diagnostic, no production/convergence sign-off')
  print(name+': '+json.dumps(result['modes'][name]),flush=True)
 return result

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--library',type=Path,required=True);p.add_argument('--full-replay',action='store_true');p.add_argument('--output',type=Path,required=True);p.add_argument('--draws',type=int,default=20_000_000);a=p.parse_args()
 if a.draws<1_000_000:p.error('At least 1M finite-LUT selections required')
 result=validate(a.library.resolve(),a.full_replay,a.draws);a.output.write_text(json.dumps(result,indent=2)+'\n')
