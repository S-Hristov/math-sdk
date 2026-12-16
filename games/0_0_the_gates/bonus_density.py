"""Per-outcome Super/Hidden safeguards, not averages and never live steering.
Stationary cascade proposal at every spin index; bounded extension rewards.
"""
from collections import Counter
from fractions import Fraction as F
VERSION='bonus-density-stationary-50pct-5blank-20261216'
MAX_BLANK_FRACTION=F(1,2);MAX_BLANK_STREAK=5
MAX_RETRIGGERS=1;MAX_ADDED_SPINS=30;MAX_TOTAL_SPINS=45
# Constant per-tier profile applies BEFORE and AFTER spin15.
CHAINS={'super':((0,1,2,3),(25,50,20,5)), 'hidden':((0,1,2,3),(35,55,9,1))}
KINDS=('addMultiplier','multiplyMultiplier','stickyWild','extraSpin','retrigger')
WEIGHTS={'super':(449,150,250,150,1),'hidden':(40,15,25,15,5)}
POLICY={'version':VERSION,'maximumBlankFraction':.5,'maximumConsecutiveBlanks':5,'maximumRetriggers':1,'maximumAddedSpins':30,'maximumTotalSpins':45,'stationaryAfterSpin15':True,'superRewardKindWeights':dict(zip(KINDS,WEIGHTS['super'])),'hiddenRewardKindWeights':dict(zip(KINDS,WEIGHTS['hidden']))}

def allowed_kinds(tier,sticky,added,retriggers):
 return [k for k in KINDS if not(k=='stickyWild'and sticky>=3)and not(k=='extraSpin'and added>=MAX_ADDED_SPINS)and not(k=='retrigger'and(retriggers>=MAX_RETRIGGERS or added+15>MAX_ADDED_SPINS))]

def metrics(events,*,strict=True):
 result={};inside=False;blank_run=0;added=retriggers=sticky=0;counts=Counter();expected=Counter();extra_expected=Counter();extra_counts=Counter()
 for e in events:
  kind=e['type']
  if kind=='freeSpinTrigger':
   if result:raise ValueError('Multiple bonus envelopes')
   if e['tier']not in CHAINS:return {}
   result={'tier':e['tier'],'bonuses':1,'spins':0,'paying':0,'blanks':0,'maximumBlankStreak':0,'retriggers':0,'addedSpins':0};inside=True
  elif inside and kind=='spinStart':sticky=len(e['stickyPositions'])
  elif inside and kind=='gateReward':
   tier=result['tier'];reward=e['reward'];k=reward['kind'];valid=allowed_kinds(tier,sticky,added,retriggers)
   if k not in valid:raise ValueError('Extension/Wild reward exceeds available budget')
   weights=dict(zip(KINDS,WEIGHTS[tier]));den=sum(weights[v]for v in valid)
   for v in KINDS:expected[v]+=F(weights[v],den)if v in valid else 0
   counts[k]+=1
   if k=='extraSpin':
    values=[v for v in(1,2,3,5)if added+v<=MAX_ADDED_SPINS];weights_v=dict(zip((1,2,3,5),(45,30,18,7)));den_v=sum(weights_v[v]for v in values)
    for v in(1,2,3,5):extra_expected[v]+=F(weights_v[v],den_v)if v in values else 0
    extra_counts[reward['spinsAdded']]+=1;added+=reward['spinsAdded']
   elif k=='retrigger':
    if reward['spinsAdded']!=15:raise ValueError('Wrong retrigger value')
    retriggers+=1;added+=15
   sticky=len(e['stickyPositions'])
  elif inside and kind=='spinWin':
   result['spins']+=1
   if e['amount']>0:result['paying']+=1;blank_run=0
   else:result['blanks']+=1;blank_run+=1;result['maximumBlankStreak']=max(result['maximumBlankStreak'],blank_run)
  elif inside and kind=='freeSpinEnd':
   inside=False
   if e['spinsPlayed']!=result['spins']or e['totalSpinsAwarded']!=15+added:raise ValueError('Density bonus counters inconsistent')
 if not result:return {}
 result.update(retriggers=retriggers,addedSpins=added,rewardCounts=dict(counts),rewardExpected={k:str(v)for k,v in expected.items()},extraCounts={str(k):v for k,v in extra_counts.items()},extraExpected={str(k):str(v)for k,v in extra_expected.items()})
 if inside:raise ValueError('Unfinished density bonus')
 if strict:check_metrics(result)
 return result

def check_metrics(m):
 if not m:return
 if m['spins']<1 or 2*m['blanks']>m['spins']:raise ValueError('More than50% blank bonus spins')
 if m['maximumBlankStreak']>MAX_BLANK_STREAK:raise ValueError('More than5 consecutive blank bonus spins')
 if m['retriggers']>MAX_RETRIGGERS or m['addedSpins']>MAX_ADDED_SPINS or m['spins']>MAX_TOTAL_SPINS:raise ValueError('Bonus duration/extension cap exceeded')

def stationary_start(self,stage,spin,keys,sticky):
 from math_targets import PAY_SYMBOLS,TIERS,COLS,ROWS,KEY,WILD
 if stage not in CHAINS:return _original_start(self,stage,spin,keys,sticky)
 if getattr(self,'_density_tier',None)!=stage:self._density_tier=stage;self._density_retriggers=0
 self.stage=stage;self.chain=self.rng.choices(*CHAINS[stage][:1],weights=CHAINS[stage][1])[0]
 n_wild=len(sticky);chosen=self.pick_symbol(list(PAY_SYMBOLS))if self.chain else None
 count=self.rng.choices((8,9,10,12),weights=(78,18,3,1))[0]if chosen else 0
 names=[KEY]*keys+([chosen]*max(0,count-n_wild)if chosen else[]);counts=Counter(names)
 while len(names)<COLS*ROWS-n_wild:
  options=[s for s in PAY_SYMBOLS if s!=chosen and counts[s]<7-n_wild]
  s=self.rng.choice(options);names.append(s);counts[s]+=1
 self.rng.shuffle(names);values=iter(names)
 return [[{'name':WILD if(c,r)in sticky else next(values)}for r in range(ROWS)]for c in range(COLS)]

def bounded_reward(self,stage,state,board):
 if stage not in CHAINS:return _original_reward(self,stage,state,board)
 from math_targets import GATE_VALUES,GATE_VALUE_WEIGHTS,MULTIPLY_VALUES,MULTIPLY_WEIGHTS,STICKY_WILD_COUNTS,STICKY_WILD_WEIGHTS,KEY,COLS,ROWS
 retriggers=getattr(self,'_density_retriggers',0);added=state.total_spins-15;valid=allowed_kinds(stage,len(state.sticky),added,retriggers);weights=dict(zip(KINDS,WEIGHTS[stage]))
 kind=self.rng.choices(valid,weights=[weights[k]for k in valid])[0]
 if kind=='addMultiplier':return {'kind':kind,'value':self.rng.choices(GATE_VALUES,weights=GATE_VALUE_WEIGHTS)[0]}
 if kind=='multiplyMultiplier':return {'kind':kind,'value':self.rng.choices(MULTIPLY_VALUES,weights=MULTIPLY_WEIGHTS)[0]}
 if kind=='stickyWild':
  cells=[(c,r)for c in range(COLS)for r in range(ROWS)if(c,r)not in state.sticky and board[c][r]['name']!=KEY]
  count=min(self.rng.choices(STICKY_WILD_COUNTS,weights=STICKY_WILD_WEIGHTS)[0],3-len(state.sticky),len(cells))
  return {'kind':kind,'positions':[{'reel':c,'row':r}for c,r in sorted(self.rng.sample(cells,count))]}
 if kind=='retrigger':self._density_retriggers=retriggers+1;return {'kind':kind,'spinsAdded':15}
 values=[v for v in(1,2,3,5)if added+v<=MAX_ADDED_SPINS];w=dict(zip((1,2,3,5),(45,30,18,7)))
 return {'kind':kind,'spinsAdded':self.rng.choices(values,weights=[w[v]for v in values])[0]}

_original_start=_original_reward=None

def install_generation():
 global _original_start,_original_reward
 from gate_driven import GateDrivenSourceMixin
 from gates_math import RandomSource
 if getattr(GateDrivenSourceMixin,'_density_policy',None)==VERSION:return
 _original_start=GateDrivenSourceMixin.start_board;_original_reward=RandomSource.reward
 GateDrivenSourceMixin.start_board=stationary_start;RandomSource.reward=bounded_reward;GateDrivenSourceMixin._density_policy=VERSION

def constraint_rows(records,*,tight=True):
 tolerance=F(1,2000)if tight else F(1,1000)
 for tier in CHAINS:
  ms=[r.get('densityMetrics',{})if r.get('triggerTier')==tier else{}for r in records]
  if not any(ms):continue
  for m in ms:check_metrics(m)
  for key in KINDS:
   for sign in(1,-1):
    yield tier+'/densityKind/'+key,[float(sign*(F(m.get('rewardCounts',{}).get(key,0))-F(m.get('rewardExpected',{}).get(key,0)))-tolerance*sum(m.get('rewardCounts',{}).values()))for m in ms],0
  for value in(1,2,3,5):
   for sign in(1,-1):
    yield tier+'/densityExtra/'+str(value),[float(sign*(F(m.get('extraCounts',{}).get(str(value),0))-F(m.get('extraExpected',{}).get(str(value),0)))-tolerance*sum(m.get('extraCounts',{}).values()))for m in ms],0

def install_fitter():
 import reward_contract,gate_weights
 if getattr(reward_contract.constraints,'_density_policy',None)==VERSION:return
 old=reward_contract.constraints
 def combined(records,*,tight=True):
  for r in records:
   if r.get('triggerTier')in CHAINS and not r.get('densityMetrics'):raise ValueError('Missing hard density metrics')
  for name,coefs,limit in old(records,tight=tight):
   if name.startswith(tuple(t+'/'+s for t in CHAINS for s in('eligible/','full/','extra'))):continue
   yield name,coefs,limit
  yield from constraint_rows(records,tight=tight)
 combined._density_policy=VERSION;combined._super_duration_policy=getattr(old,'_super_duration_policy',None);combined._symbol_policy=getattr(old,'_symbol_policy',None)
 reward_contract.constraints=combined;gate_weights.constraints=combined

def verify(rows):
 result={}
 for tier in CHAINS:
  ms=[(r['densityMetrics'],w)for r,w in rows if r.get('triggerTier')==tier]
  if not ms:continue
  for m,w in ms:check_metrics(m)
  result[tier]={'records':len(ms),'maximumBlankFraction':max(m['blanks']/m['spins']for m,w in ms),'maximumBlankStreak':max(m['maximumBlankStreak']for m,w in ms),'maximumPlayedSpins':max(m['spins']for m,w in ms),'maximumAddedSpins':max(m['addedSpins']for m,w in ms),'maximumRetriggers':max(m['retriggers']for m,w in ms),'weightedPayingSpinShare':sum(m['paying']*w for m,w in ms)/sum(m['spins']*w for m,w in ms)}
 return result
