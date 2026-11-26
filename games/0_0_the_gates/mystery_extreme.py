"""Separate Mystery Extreme economics. Offline weights only; no payout mutation."""
from fractions import Fraction

MODE = 'MYSTERY_EXTREME'
COST = 400
RTP = Fraction(961, 1000)
MIX = {'normal': Fraction(1, 2), 'super': Fraction(7, 20), 'hidden': Fraction(3, 20)}


def hidden_mean(normal_mean, super_mean):
    """Retain Normal/Super conditional laws; balance Extreme's Hidden separately."""
    mean = (COST * RTP - MIX['normal'] * normal_mean - MIX['super'] * super_mean) / MIX['hidden']
    if mean <= 0:
        raise ValueError('Normal/Super already exhaust the Extreme return budget')
    return mean


def integer_scale(weights, target_mass):
    """Exact scaling only. Never silently round probabilities or produce zero rows."""
    if not weights or any(type(w) is not int or w <= 0 for w in weights):
        raise ValueError('Positive integer weights required')
    total = sum(weights)
    result = [Fraction(w * target_mass, total) for w in weights]
    if any(w.denominator != 1 or w <= 0 for w in result):
        raise ValueError('Lookup scale cannot preserve the conditional distribution exactly')
    return [int(w) for w in result]


def verify_law(rows, scale):
    """Validate the actual final integer law, not floating solver diagnostics."""
    total = 0
    moment = 0
    tier_mass = {tier: 0 for tier in MIX}
    tier_moment = dict(tier_mass)
    for record, weight in rows:
        if type(weight) is not int or weight <= 0:
            raise ValueError('Weights must be positive integers')
        payout = record['payoutMultiplier']
        if type(payout) is not int or not 0 <= payout <= 2_500_000:
            raise ValueError('Invalid evaluated payout')
        tier = record['triggerTier']
        if tier not in MIX:
            raise ValueError('Unexpected bonus tier')
        total += weight
        moment += weight * payout
        tier_mass[tier] += weight
        tier_moment[tier] += weight * payout
    if total != scale or scale <= 0 or scale >= 2**53:
        raise ValueError('Unsafe or mismatched lookup scale')
    if any(Fraction(tier_mass[t], total) != MIX[t] for t in MIX):
        raise ValueError('Extreme tier mix must be exactly 50/35/15')
    if Fraction(moment, total * 100 * COST) != RTP:
        raise ValueError('Extreme RTP must be exactly 96.1%')
    return {
        'mode': MODE, 'cost': COST, 'rtpExact': str(RTP), 'rtp': float(RTP),
        'meanBaseBetX': moment / total / 100, 'totalWeight': total,
        'tierMix': {t: float(MIX[t]) for t in MIX},
        'tierMeansX': {t: tier_moment[t] / tier_mass[t] / 100 for t in MIX},
    }
