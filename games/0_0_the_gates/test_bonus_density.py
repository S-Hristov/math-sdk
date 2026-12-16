import subprocess,sys,unittest
from pathlib import Path
class Density(unittest.TestCase):
 def test_hard_caps_and_stationary_source(self):
  root=Path(__file__).parent.resolve()
  code=r'''
import sys,random,copy
from pathlib import Path
root=Path(sys.argv[1]);sys.path[:0]=[str(root/'mystery-staging/source_snapshot'),str(root)]
import bonus_density as d
from gates_math import GateDrivenSource,BonusState
m={'spins':20,'blanks':10,'maximumBlankStreak':5,'retriggers':1,'addedSpins':30}
d.check_metrics(m)
for key,value in [('blanks',11),('maximumBlankStreak',6),('retriggers',2),('addedSpins',31),('spins',46)]:
 try:d.check_metrics({**m,key:value});raise AssertionError(key)
 except ValueError:pass
d.install_generation()
for tier in ('super','hidden'):
 a=GateDrivenSource(random.Random(75),'base',55);b=GateDrivenSource(random.Random(75),'base',55)
 first=a.start_board(tier,1,0,set());later=b.start_board(tier,16,0,set());assert first==later
 for _ in range(100):
  source=GateDrivenSource(random.Random(_),'base',55);state=BonusState(total_spins=45)
  for i in range(10):assert source.reward(tier,state,first)['kind']not in('extraSpin','retrigger')
assert 'retrigger'not in d.allowed_kinds('hidden',0,0,1)
assert d.metrics([])=={}
print('PASS:50%/5blank/1retrigger/30added/45total hard caps; identical seeded spin1/spin16 proposal; exhausted budgets do not award spins')
'''
  p=subprocess.run([sys.executable,'-c',code,str(root)],text=True,capture_output=True)
  self.assertEqual(p.returncode,0,p.stdout+p.stderr)

class EmptySpinDefinition(unittest.TestCase):
 def test_counts_only_played_bonus_spins_and_rejects_bad_long_shape(self):
  import importlib.util
  p=Path(__file__).parent/'bonus_density.py';spec=importlib.util.spec_from_file_location('density_test',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
  events=[{'type':'spinWin','amount':0},{'type':'freeSpinTrigger','tier':'super'}]
  events +=[{'type':'spinWin','amount':a}for a in(0,0,1,0,1,1)]
  events +=[{'type':'freeSpinEnd','spinsPlayed':6,'totalSpinsAwarded':15},{'type':'spinWin','amount':0}]
  v=m.metrics(events);self.assertEqual((v['spins'],v['blanks'],v['maximumBlankStreak']),(6,3,2))
  with self.assertRaisesRegex(ValueError,'50%'):m.check_metrics({'spins':90,'blanks':81,'maximumBlankStreak':5,'retriggers':0,'addedSpins':0})
  with self.assertRaisesRegex(ValueError,'5 consecutive'):m.check_metrics({'spins':30,'blanks':10,'maximumBlankStreak':6,'retriggers':1,'addedSpins':15})

if __name__=='__main__':unittest.main()
