import random,unittest
from types import SimpleNamespace
from symbol_proposal import WEIGHTS,pick_symbol
from symbol_participation import SYMBOLS,PREMIUM
from production_symbol_support import replacements
class ProposalTests(unittest.TestCase):
 def test_all_symbols_have_positive_support(self):
  self.assertEqual(set(WEIGHTS),set(SYMBOLS));self.assertGreater(min(WEIGHTS.values()),0)
  self.assertGreater(sum(WEIGHTS[s] for s in PREMIUM)/sum(WEIGHTS.values()),.25)
 def test_seed_and_restricted_legal_support(self):
  a=SimpleNamespace(rng=random.Random(44));b=SimpleNamespace(rng=random.Random(44))
  self.assertEqual([pick_symbol(a,SYMBOLS) for _ in range(100)],[pick_symbol(b,SYMBOLS) for _ in range(100)])
  self.assertEqual(pick_symbol(a,['GUARDIAN_MASK']),'GUARDIAN_MASK')
  with self.assertRaises(ValueError):pick_symbol(a,[])
 def test_selection_preserves_all_anchors(self):
  rs=[{'payoutMultiplier':2500000 if i==7 else 100,'has1000Reward':i==8,'symbolMetrics':{'premiumClusters':0,'clusters':10},'generation':{'sharedPlanDigest':str(i)}} for i in range(15)]
  ids=replacements(rs,5);self.assertEqual(ids,replacements(rs,5));self.assertEqual(len(ids),5);self.assertFalse(ids.intersection({0,1,2,3,7,8}))
if __name__=='__main__':unittest.main()
