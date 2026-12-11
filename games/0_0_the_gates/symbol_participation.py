"""User-approved conditional bonus symbol participation, offline only.
Count paid clusters, not appearances, near-wins, cell counts or payout shares.
No edits to outcomes, awards, boards or the live RNG.
"""
from collections import Counter
from fractions import Fraction as F

POLICY_VERSION = 'bonus-symbol-participation-20261211'
SYMBOLS = ('GUARDIAN_MASK','SUN_MEDALLION','SACRED_EYE','RUNE_CHALICE','CRYSTAL_ORB',
           'RED_GEM','BLUE_GEM','GREEN_GEM','PURPLE_GEM','AMBER_GEM')
PREMIUM = frozenset(SYMBOLS[:5])
MIN_PREMIUM_SHARE = F(1,4)
MIN_PREMIUM_BONUS_RATE = F(7,10)
MIN_SYMBOL_SHARE = F(1,50)

def symbol_metrics(events):
    result = {}; inside = False
    for e in events:
        if e['type'] == 'freeSpinTrigger':
            if result: raise ValueError('Multiple bonus envelopes')
            result = {'tier': e['tier'], 'bonuses': 1, 'clusters': 0, 'premiumClusters': 0, 'premiumBonus': 0, **{s:0 for s in SYMBOLS}}
            inside = True
        elif e['type'] == 'freeSpinEnd': inside = False
        elif inside and e['type'] == 'cascadeWin':
            for w in e['wins']:
                s = w['symbol']
                if s not in SYMBOLS: raise ValueError('Unknown paid symbol: '+s)
                result[s] += 1; result['clusters'] += 1
                if s in PREMIUM: result['premiumClusters'] += 1; result['premiumBonus'] = 1
    return result

def constraints(records, *, tight=True):
    for r in records:
        if r.get('triggerTier') and not r.get('symbolMetrics'):
            raise ValueError('Missing independently measured symbolMetrics')
    margin = F(1,10000) if tight else F(0)
    for tier in ('normal','super','hidden'):
        ms = [r.get('symbolMetrics',{}) if r.get('symbolMetrics',{}).get('tier') == tier else {} for r in records]
        if not any(ms): continue
        for key,den,minimum in [('premiumClusters','clusters',MIN_PREMIUM_SHARE),('premiumBonus','bonuses',MIN_PREMIUM_BONUS_RATE)]+[(s,'clusters',MIN_SYMBOL_SHARE) for s in SYMBOLS]:
            yield tier+' symbol '+key, [float((minimum+margin)*m.get(den,0)-m.get(key,0)) for m in ms], 0

def check(rows):
    summaries = {}
    for tier in ('normal','super','hidden'):
        sums = Counter()
        for r,w in rows:
            if type(w) is not int or w < 1: raise ValueError('Nonpositive/noninteger weight')
            m = r.get('symbolMetrics',{})
            if r.get('triggerTier') == tier and not m: raise ValueError('Missing symbolMetrics')
            if m.get('tier') == tier: sums.update({k:v*w for k,v in m.items() if k != 'tier'})
        if not sums['bonuses']: continue
        if not sums['clusters']: raise ValueError(tier+': no paying clusters')
        ratios = {'premiumClusterShare':F(sums['premiumClusters'],sums['clusters']), 'premiumBonusRate':F(sums['premiumBonus'],sums['bonuses'])}
        shares = {s:F(sums[s],sums['clusters']) for s in SYMBOLS}
        if ratios['premiumClusterShare'] < MIN_PREMIUM_SHARE or ratios['premiumBonusRate'] < MIN_PREMIUM_BONUS_RATE or min(shares.values()) < MIN_SYMBOL_SHARE:
            raise ValueError(tier+': symbol participation contract failed')
        summaries[tier] = {**{k:float(v) for k,v in ratios.items()}, 'symbolClusterShares':{s:float(v) for s,v in shares.items()}, 'exactRatios':{k:str(v) for k,v in ratios.items()}, 'weightedCounts':dict(sums)}
    return {'version':POLICY_VERSION,'tiers':summaries}

def install_fitter_policy():
    import gate_weights, reward_contract
    if getattr(reward_contract.constraints,'_symbol_policy',None) == POLICY_VERSION: return
    original = reward_contract.constraints
    def combined(records, *, tight=True):
        yield from original(records,tight=tight)
        yield from constraints(records,tight=tight)
    combined._symbol_policy = POLICY_VERSION
    combined._super_duration_policy = getattr(original, '_super_duration_policy', None)
    reward_contract.constraints = combined
    gate_weights.constraints = combined
