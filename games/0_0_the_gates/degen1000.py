"""Offline1000x Feature spin. One paid spin; no Keys/Free Spins.
The ordinary evaluator pays real cascades from an active1000x multiplier;
every third winning cascade opens an ordinary additive Gate. Never a1000x payout floor.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction as F
import hashlib,json,random
from gates_math import (Round,BonusState,RandomSource,GateDrivenSource,balanced_board,
 evaluate_board,removed_cells,tumble,seed_for,win_level,positions)
from math_targets import PAY_SYMBOLS,KEY,WILD,GATE_VALUES,MAX_WIN_AMOUNT,COLS,ROWS

MODE='DEGEN';COST=1000;MULTIPLIER=1000;RTP=F(961,1000);SEED=20261216
VERSION='the-gates-degen1000-20261216'
MINIMUM=100000
MAX_PROBABILITY=F(1,250000) # conservative new-mode tail assumption; does not alter other modes
TAIL_LIMITS={500000:F(9,1000),1000000:F(45,10000),2000000:F(3,10000)}
SYMBOL_WEIGHTS=(1,3,5,7,10,12,16,20,25,30)

class Source(GateDrivenSource):
 def __init__(self,rng,index):
  super().__init__(rng,'base',index);self.index=index
  self.chain=rng.choices((0,1,2,3,4,6,9),weights=(25,40,20,10,3,1,1))[0]
 def pick_symbol(self,choices):
  weights=dict(zip(PAY_SYMBOLS,SYMBOL_WEIGHTS))
  return self.rng.choices(choices,weights=[weights[s]for s in choices])[0]
 def start_board(self,stage,spin,keys,sticky):
  if stage!='base' or spin!=0 or keys or sticky:raise ValueError('DEGEN is one nonbonus spin')
  if self.index==0:return balanced_board(self.rng,0,'GUARDIAN_MASK',12)
  if self.index==1:self.chain=0
  if self.index==2:self.chain=1;symbol='AMBER_GEM';count=8
  else:
   symbol=self.pick_symbol(list(PAY_SYMBOLS))if self.chain else None
   count=self.rng.choices((8,9,10,12),weights=(78,18,3,1))[0]if symbol else 0
  names=[symbol]*count;counts=Counter(names)
  while len(names)<COLS*ROWS:
   options=[s for s in PAY_SYMBOLS if s!=symbol and counts[s]<7]
   s=self.rng.choice(options);names.append(s);counts[s]+=1
  self.rng.shuffle(names);values=iter(names)
  return [[{'name':next(values)}for _ in range(ROWS)]for _ in range(COLS)]


def generate(identifier):
 rng=random.Random(seed_for(SEED,VERSION,identifier));source=Source(rng,identifier)
 r=Round(source);r.spin('base',BonusState(multiplier=MULTIPLIER,multiplier_active=True),keys=0)
 if r.total==MAX_WIN_AMOUNT:r.emit('maxWin',amount=MAX_WIN_AMOUNT)
 r.emit('setWin',amount=r.total,winLevel=win_level(r.total));r.emit('finalWin',amount=r.total)
 return {'id':identifier,'events':r.events,'payoutMultiplier':r.total,'criteria':'degen',
         'baseGameWins':r.total/100,'freeGameWins':0}


def digest(events):return hashlib.sha256(json.dumps(events,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def validate(book):
 """Independent ordered event replay from boards/paytable; never trusts declared wins."""
 def need(value,message):
  if not value:raise ValueError(message)
 need(set(book)=={'id','events','payoutMultiplier','criteria','baseGameWins','freeGameWins'},'Wrong SDK field set')
 need(type(book['id'])is int and book['id']>=0,'Invalid ID')
 need(book['criteria']=='degen','Wrong criterion')
 need(type(book['payoutMultiplier'])is int and 0<=book['payoutMultiplier']<=MAX_WIN_AMOUNT,'Invalid book award')
 phase='start';board=None;wins=[];removed=set();cascade=gate=raw=0;multiplier=MULTIPLIER;settled=0;capped=False;seen_cap=False;clusters=Counter()
 def after_win():return 'spinWin'if raw*multiplier>=MAX_WIN_AMOUNT else'tumbleRemove'
 for i,e in enumerate(book['events']):
  need(e.get('index')==i,'Noncontiguous event index');kind=e['type']
  if kind=='spinStart':
   need(phase=='start' and e['spinId']==0 and e['freeSpin']==0 and e['tier']is None and e['gameType']=='basegame','Invalid single spin identity')
   need(e['multiplier']==MULTIPLIER and e['multiplierActive']is True and not e['stickyPositions']and e.get('gateProgressStart',0)==0,'Missing guaranteed1000x starting state')
   phase='initialReveal'
  elif kind=='reveal':
   need(phase in('initialReveal','refillReveal'),'Reveal out of order');b=e['board']
   need(len(b)==COLS and all(len(c)==ROWS for c in b),'Wrong board size')
   need(all(cell=={'name':cell.get('name')}and cell['name']in PAY_SYMBOLS for c in b for cell in c),'Keys/Wilds/unknown symbol forbidden')
   need(e['spinId']==0 and e['cascadeIndex']==cascade and e['gameType']=='basegame'and e['numReels']==COLS and e['numRows']==ROWS,'Reveal identity mismatch')
   if phase=='initialReveal':need(e['movements']==[],'Initial movement invalid')
   else:
    expected,movements=tumble(board,removed,lambda c,r:b[c][r]['name'])
    need(expected==b and movements==e['movements'],'Illegal gravity/refill')
   board=deepcopy(b);wins=evaluate_board(board);phase='cascadeWin'if wins else'spinWin'
  elif kind=='cascadeWin':
   need(phase=='cascadeWin','Cascade out of order');cascade+=1
   need(cascade<=100,'Cascade guard');amount=sum(w['rawAmount']for w in wins);raw+=amount
   need(e['wins']==wins and e['spinId']==0 and e['cascadeIndex']==cascade,'Paid symbol/paytable mismatch')
   need(e['rawAmount']==amount and e['rawSpinWin']==raw,'Raw award mismatch')
   clusters.update(w['symbol']for w in wins);phase='gateProgress'
  elif kind=='gateProgress':
   need(phase=='gateProgress'and e['spinId']==0 and e['cascadeIndex']==cascade and e['progress']==(cascade-1)%3+1,'Gate meter mismatch')
   phase='gateOpen'if cascade%3==0 else after_win()
  elif kind=='gateOpen':
   gate+=1;need(phase=='gateOpen'and e['spinId']==0 and e['gate']==gate and e['cascadeIndex']==cascade and e['rewardCount']==1,'Gate not earned by3 real wins');phase='gateReward'
  elif kind=='gateReward':
   need(phase=='gateReward','Gate reward out of order');reward=e['reward']
   need(reward['kind']=='addMultiplier'and reward['value']in GATE_VALUES,'Only ordinary additive gate rewards permitted')
   need(e['previousMultiplier']==multiplier and e['order']==1 and e['gate']==gate and e['spinId']==0,'Reward identity mismatch');multiplier+=reward['value']
   need(e['multiplier']==multiplier and e['multiplierActive']is True and e['totalFs']==15 and not e['stickyPositions'],'Gate state mismatch')
   phase=after_win()
  elif kind=='tumbleRemove':
   need(phase=='tumbleRemove','Removal out of order');removed=removed_cells(wins,set())
   need(e['positions']==positions(removed)and e['spinId']==0 and e['cascadeIndex']==cascade,'Wrong removal set');phase='refillReveal'
  elif kind=='spinWin':
   need(phase=='spinWin','Premature settlement');settled=min(MAX_WIN_AMOUNT,raw*multiplier);capped=settled==MAX_WIN_AMOUNT
   need(e['rawAmount']==raw and e['multiplier']==multiplier and e['uncappedAmount']==raw*multiplier,'Wrong whole-spin1000x arithmetic')
   need(e['amount']==settled and e['capped']==capped and e['cascades']==cascade and e['spinId']==0 and e['scatterCount']==0 and e['scatterAmount']==0,'Wrong settlement/cap/scatter');phase='setTotalWin'
  elif kind=='setTotalWin':need(phase=='setTotalWin'and e['amount']==settled,'Wrong cumulative amount');phase='entryDone'
  elif kind=='maxWin':need(phase=='entryDone'and capped and not seen_cap and e['amount']==MAX_WIN_AMOUNT,'Spurious cap event');seen_cap=True
  elif kind=='setWin':need(phase=='entryDone'and e['amount']==settled and e['winLevel']==win_level(settled)and seen_cap==capped,'Wrong final presentation');phase='finalWin'
  elif kind=='finalWin':need(phase=='finalWin'and e['amount']==settled==book['payoutMultiplier']and i==len(book['events'])-1,'Wrong terminal total');phase='end'
  else:raise ValueError('Unapproved event: '+kind)
 need(phase=='end','Incomplete spin')
 need(F(str(book['baseGameWins']))*100==settled and book['freeGameWins']==0,'Component total mismatch')
 return {'id':book['id'],'payout':settled,'cascades':cascade,'gates':gate,'clusters':dict(clusters),'finalMultiplier':multiplier,'events':len(book['events']),'eventDigest':digest(book['events'])}
