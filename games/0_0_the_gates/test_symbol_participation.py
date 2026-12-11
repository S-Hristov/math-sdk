import unittest
from fractions import Fraction as F
from symbol_participation import SYMBOLS, PREMIUM, symbol_metrics, constraints, check

class SymbolsTest(unittest.TestCase):
 def test_counts_only_real_bonus_clusters(self):
  events=[{'type':'cascadeWin','wins':[{'symbol':SYMBOLS[0]}]}, {'type':'freeSpinTrigger','tier':'normal'}, {'type':'cascadeWin','wins':[{'symbol':SYMBOLS[0]},{'symbol':SYMBOLS[-1]}]}, {'type':'freeSpinEnd'}, {'type':'cascadeWin','wins':[{'symbol':SYMBOLS[0]}]}]
  m=symbol_metrics(events)
  self.assertEqual((m['clusters'],m['premiumClusters'],m['premiumBonus']),(2,1,1))
  self.assertEqual(m[SYMBOLS[0]],1)
 def test_balanced_bonus_passes_and_low_only_fails(self):
  m={'tier':'normal','bonuses':1,'clusters':10,'premiumClusters':5,'premiumBonus':1,**{s:1 for s in SYMBOLS}}
  r={'triggerTier':'normal','symbolMetrics':m}
  self.assertEqual(check([(r,100)])['tiers']['normal']['premiumClusterShare'],.5)
  self.assertTrue(all(sum(coef)<=0 for _,coef,_ in constraints([r])))
  m={**m,'premiumClusters':0,'premiumBonus':0}
  with self.assertRaisesRegex(ValueError,'contract failed'):check([({**r,'symbolMetrics':m},100)])
 def test_missing_metadata_fails_closed(self):
  with self.assertRaisesRegex(ValueError,'Missing'):list(constraints([{'triggerTier':'super'}]))
 def test_no_bonus_not_constrained(self):
  self.assertEqual(symbol_metrics([]),{})
  self.assertEqual(list(constraints([{'triggerTier':None}])),[])
 def test_each_symbol_floor_is_hard(self):
  m={'tier':'hidden','bonuses':1,'clusters':100,'premiumClusters':50,'premiumBonus':1,**{s:10 for s in SYMBOLS}}
  m[SYMBOLS[0]]=1
  with self.assertRaisesRegex(ValueError,'contract failed'):check([({'triggerTier':'hidden','symbolMetrics':m},1)])
if __name__ == '__main__':unittest.main()
