"""Deterministic offline candidate diversity; never used by live wagering.
Every proposal is constructed before reveal and evaluated by the ordinary engine.
Published integer weights, not these proposal weights, define delivered frequency.
"""
from symbol_participation import SYMBOLS
VERSION = 'premium-candidate-diversity-20261211'
WEIGHTS = dict(zip(SYMBOLS,(5,6,7,8,10,12,14,16,18,20)))

def pick_symbol(source, choices):
    if not choices: raise ValueError('Empty legal symbol support')
    return source.rng.choices(choices,weights=[WEIGHTS[s] for s in choices])[0]

def install():
    from gate_driven import GateDrivenSourceMixin
    GateDrivenSourceMixin.pick_symbol = pick_symbol
