"""Approved Super duration limits; exact offline-law checks, never live steering."""
from fractions import Fraction as F

LONG_SPINS = 30
LONG_MIN_BONUS = 50000  # book units: 500x base bet, bonus-only (excludes entry)
LONG_MAX_RATE = F(1,100)
MEDIUM_SPINS = 20
RECOUP_MIN_BONUS = 30000  # 300x direct Super buy cost
RECOUP_TARGET = F(4,5)  # explicit interpretation of "most": >=80% of 20+ spins


def bonus_units(record):
    value = F(str(record['freeGameWins'])) * 100
    if value.denominator != 1 or value < 0:
        raise ValueError('Invalid bonus-only book amount')
    return int(value)


def allowed(record):
    return (record['triggerTier'] != 'super' or record['experience']['freeSpins'] < LONG_SPINS
            or bonus_units(record) >= LONG_MIN_BONUS)


def constraint_rows(records, *, tight=True):
    super_mask = [r['triggerTier']=='super' for r in records]
    if not any(super_mask):
        return
    long = [int(s and r['experience']['freeSpins']>=LONG_SPINS) for r,s in zip(records,super_mask)]
    medium = [int(s and r['experience']['freeSpins']>=MEDIUM_SPINS) for r,s in zip(records,super_mask)]
    recoup = [int(m and bonus_units(r)>=RECOUP_MIN_BONUS) for r,m in zip(records,medium)]
    # Fit slightly inside hard limits for integer repair; exact publication
    # validation below checks the approved <=1% / >=80%, never relaxed limits.
    yield 'Super 30+ rate', [n-(.0099 if tight else .01)*int(s) for n,s in zip(long,super_mask)],0
    yield 'Super 20+ recoup', [(.801 if tight else .8)*m-p for m,p in zip(medium,recoup)],0


def verify(rows, label='SUPER'):
    total=long=medium=recoup=0
    for record,weight in rows:
        if type(weight) is not int or weight<=0:
            raise ValueError('Positive integer weights required')
        if record['triggerTier']!='super':
            continue
        if not allowed(record):
            raise ValueError(label+': 30+ spins below 500x bonus payout')
        total+=weight
        n=record['experience']['freeSpins']
        if n>=LONG_SPINS:long+=weight
        if n>=MEDIUM_SPINS:
            medium+=weight
            if bonus_units(record)>=RECOUP_MIN_BONUS:recoup+=weight
    if not total:
        return {'hasSuper':False}
    if F(long,total)>LONG_MAX_RATE:
        raise ValueError(label+': 30+ rate exceeds 1%')
    if medium and F(recoup,medium)<RECOUP_TARGET:
        raise ValueError(label+': fewer than 80% of 20+ spins recoup 300x')
    return {'hasSuper':True,'longThresholdSpins':LONG_SPINS,'longMinimumBonusX':500,
            'longProbabilityExact':str(F(long,total)),'longProbability':float(F(long,total)),
            'mediumThresholdSpins':MEDIUM_SPINS,'recoupMinimumBonusX':300,
            'recoupProbabilityGiven20Plus':float(F(recoup,medium)) if medium else None,
            'probability20Plus':float(F(medium,total)),'payoutScope':'bonus only; entry credit excluded',
            'weightedCounts':{'super':total,'30plus':long,'20plus':medium,'20plusRecoup':recoup}}

POLICY_VERSION = 'super-duration-30-500-1pct-20261126'
REWARD_KIND_TARGETS = {'addMultiplier':F(445,1000),'multiplyMultiplier':F(15,100),
                       'stickyWild':F(25,100),'extraSpin':F(15,100),'retrigger':F(5,1000)}


def reward_constraints(records, original, *, tight=True):
    """Explicit Super-only odds revision; other tiers and inner rewards unchanged."""
    for name,coefs,limit in original(records,tight=tight):
        if name.startswith(('super/eligible/','super/full/')):
            continue
        yield name,coefs,limit
    metrics=[r.get('rewardMetrics',{}) if r.get('triggerTier')=='super' else {} for r in records]
    if any(metrics):
        tolerance=F(1,10000) if tight else F(2,10000)
        for state in ('eligible','full'):
            for kind,p in REWARD_KIND_TARGETS.items():
                if state=='full' and kind=='stickyWild':continue
                p=p if state=='eligible' else p/F(3,4)
                num=[m.get(state+'/'+kind,0)for m in metrics];den=[m.get(state,0)for m in metrics]
                yield 'super/'+state+'/'+kind+' upper',[float(F(n)-(p+tolerance)*d)for n,d in zip(num,den)],0
                yield 'super/'+state+'/'+kind+' lower',[float((p-tolerance)*d-F(n))for n,d in zip(num,den)],0
    yield from constraint_rows(records,tight=tight)


def install_fitter_policy():
    """Install one explicit offline contract adapter; never used by live playback."""
    import gate_weights
    import reward_contract
    if getattr(reward_contract.constraints,'_super_duration_policy',None)==POLICY_VERSION:
        return
    original=reward_contract.constraints
    def constrained(records,*,tight=True):
        yield from reward_constraints(records,original,tight=tight)
    constrained._super_duration_policy=POLICY_VERSION
    reward_contract.constraints=constrained
    gate_weights.constraints=constrained
