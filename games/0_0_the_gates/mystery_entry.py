"""Legal Mystery entry boards, constructed/evaluated offline before reveal.
Both modes: one Key on reel1 and reel2; anticipation on reels3..6.
No-bonus: exactly two Keys and zero wins. Bonus entry: final Key on reel6.
Bonus input plans and all previously evaluated payouts remain unchanged.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction as F
import random
from gates_math import Round,BonusState,tumble,evaluate_board,key_positions,seed_for,win_level
from math_targets import PAY_SYMBOLS,KEY,COLS,ROWS,TRIGGER_KEYS

VERSION='mystery-entry-r1-r2-tease-r3-r6-20261214'
SEED=20261214
ANTICIPATION=[0,0,1,1,1,1]

def make_board(rng,keys,raw=0):
    if keys not in (2,3,4,5):raise ValueError('Mystery requires2..5 Keys')
    counts_by_raw={0:0,20:8,50:10,150:12}
    if raw not in counts_by_raw:raise ValueError('Unsupported evaluated entry award; never rewrite it')
    columns=[0,1]+(rng.sample([2,3,4],keys-3)+[5] if keys>=3 else [])
    spots={(c,rng.randrange(ROWS)) for c in columns}
    names=['AMBER_GEM']*counts_by_raw[raw];counts=Counter(names)
    while len(names)<COLS*ROWS-keys:
        allowed=[s for s in PAY_SYMBOLS if counts[s]<7 and (not raw or s!='AMBER_GEM')]
        s=rng.choice(allowed);names.append(s);counts[s]+=1
    rng.shuffle(names);values=iter(names)
    return [[{'name':KEY if (c,row) in spots else next(values)}for row in range(ROWS)]for c in range(COLS)]

class EntrySource:
    def __init__(self,rng,keys,raw):self.rng=rng;self.keys=keys;self.raw=raw
    def start_board(self,stage,spin,keys,sticky):
        if sticky or spin!=0:raise ValueError('Entry source used outside entry spin')
        return make_board(self.rng,self.keys,self.raw)
    def refill(self,board,removed,cascade):
        counts=Counter(board[c][r]['name']for c in range(COLS)for r in range(ROWS)if(c,r)not in removed)
        def draw(c,r):
            options=[s for s in PAY_SYMBOLS if counts[s]<7]
            s=self.rng.choice(options);counts[s]+=1;return s
        return tumble(board,removed,draw)

def entry(keys,raw,identity):
    r=Round(EntrySource(random.Random(seed_for(SEED,VERSION,identity)),keys,raw))
    board=r.spin('base',BonusState(),keys)
    reveal=next(e for e in r.events if e['type']=='reveal')
    reveal.update(anticipation=ANTICIPATION.copy(),mysteryEntry=True)
    return r,board

def compile_bonus(book,identifier):
    tier=book['triggerTier'];keys=TRIGGER_KEYS[tier]
    amount=F(str(book['baseGameWins']))*100
    if amount.denominator!=1:raise ValueError('Noninteger entry units')
    raw=int(amount)-{3:200,4:1000,5:5000}[keys]
    r,board=entry(keys,raw,(tier,book['poolId']))
    if r.total!=int(amount):raise ValueError('New entry changed evaluated payout')
    start=next(i for i,e in enumerate(book['events'])if e['type']=='freeSpinTrigger')
    suffix=deepcopy(book['events'][start:]);trigger=suffix[0]
    trigger.update(source='mystery',positions=key_positions(board),scatterCount=keys)
    events=r.events+[{'type':'mysterySelect','tier':tier,'scatterCount':keys,'positions':key_positions(board)}]+suffix
    for i,e in enumerate(events):e['index']=i
    return {**book,'id':identifier,'events':events}

def compile_none(identifier):
    r,board=entry(2,0,('none',identifier))
    if r.total or evaluate_board(board):raise ValueError('No-bonus entry unexpectedly wins')
    r.emit('setWin',amount=0,winLevel=win_level(0));r.emit('finalWin',amount=0)
    return {'id':identifier,'criteria':'zero','poolId':identifier,'seed':str(SEED),
            'generation':{'mode':'MYSTERY_EXTREME','mysteryEntryVersion':VERSION},
            'events':r.events,'payoutMultiplier':0,'baseGameWins':0,'freeGameWins':0,'triggerTier':None}

def check_entry(book,mode):
    if mode not in ('MYSTERY','MYSTERY_EXTREME'):raise ValueError('Wrong Mystery mode')
    reveals=[e for e in book['events']if e['type']=='reveal'and e['gameType']=='basegame']
    if not reveals:raise ValueError('Missing Mystery entry reveal')
    first=reveals[0];board=first['board'];keys=key_positions(board)
    if first.get('anticipation')!=ANTICIPATION or first.get('mysteryEntry')is not True:raise ValueError('Missing all-reel anticipation contract')
    if sum(p['reel']==0 for p in keys)!=1 or sum(p['reel']==1 for p in keys)!=1:raise ValueError('Keys must start on reel1 and reel2')
    if len({p['reel']for p in keys})!=len(keys):raise ValueError('At most one Key per reel')
    triggers=[e for e in book['events']if e['type']=='freeSpinTrigger'];selectors=[e for e in book['events']if e['type']=='mysterySelect']
    if not triggers:
        if mode!='MYSTERY_EXTREME' or len(keys)!=2 or book['payoutMultiplier']!=0 or book['baseGameWins']!=0 or book['freeGameWins']!=0:raise ValueError('No-bonus branch must have exactly2 Keys and zero payout')
        if selectors or any(e['type']in('updateFreeSpin','freeSpinEnd','gateOpen','gateReward','cascadeWin')for e in book['events']):raise ValueError('No-bonus branch has bonus/win events')
        if any(len(key_positions(e['board']))!=2 or evaluate_board(e['board'])for e in reveals):raise ValueError('No-bonus board is not a blank2-Key entry')
        return 'none'
    if len(triggers)!=1 or len(selectors)!=1:raise ValueError('Invalid bonus/selector envelope')
    t=triggers[0];s=selectors[0];tier=t['tier']
    if mode=='MYSTERY_EXTREME' and tier=='normal':raise ValueError('Normal is forbidden in Extreme')
    if t['source']!='mystery' or any(t[k]!=s[k]for k in('tier','positions','scatterCount')):raise ValueError('Selector/trigger mismatch')
    if len(keys)!=TRIGGER_KEYS[tier] or not any(p['reel']==5 for p in keys):raise ValueError('Final Key must land on reel6')
    return tier
