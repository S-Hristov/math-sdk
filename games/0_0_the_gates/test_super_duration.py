import unittest
from fractions import Fraction as F
from super_duration import allowed,verify,constraint_rows,reward_constraints,REWARD_KIND_TARGETS

def record(spins=30,pay=500,tier='super'):
 return {'triggerTier':tier,'experience':{'freeSpins':spins},'freeGameWins':pay}

class DurationContract(unittest.TestCase):
 def test_hard_boundary_bonus_only(self):
  self.assertTrue(allowed(record(29,0)))
  self.assertFalse(allowed(record(30,499.99)))
  self.assertTrue(allowed(record(30,500)))
  self.assertTrue(allowed(record(56,501)))
  self.assertTrue(allowed(record(100,0,'hidden')))
 def test_exact_rate_boundary(self):
  self.assertEqual(verify([(record(15,10),99),(record(),1)])['longProbability'],.01)
  with self.assertRaises(ValueError):verify([(record(15,10),98),(record(),2)])
  with self.assertRaises(ValueError):verify([(record(56,100),1)])
 def test_most_means_80_percent_of_20_plus(self):
  self.assertEqual(verify([(record(20,300),4),(record(20,100),1)])['recoupProbabilityGiven20Plus'],.8)
  with self.assertRaises(ValueError):verify([(record(20,300),3),(record(20,100),2)])
 def test_integer_weights_required(self):
  for w in [0,-1,True,1.0]:
   with self.assertRaises(ValueError):verify([(record(15,0),w)])
 def test_other_tiers_unchanged_and_kind_targets_normalized(self):
  self.assertEqual(sum(REWARD_KIND_TARGETS.values()),F(1))
  self.assertEqual(REWARD_KIND_TARGETS['retrigger'],F(1,200))
  def original(rs,**kw):
   for name in ['hidden/full/retrigger upper','super/eligible/retrigger lower','super/boost2 upper','normal gates upper']:
    yield name,[0],0
  names=[n for n,c,b in reward_constraints([record(15,0,'hidden')],original)]
  self.assertIn('hidden/full/retrigger upper',names)
  self.assertIn('super/boost2 upper',names)
  self.assertIn('normal gates upper',names)
  self.assertNotIn('super/eligible/retrigger lower',names)
 def test_publication_bounds_are_not_solver_margins(self):
  rs=[record()]
  fit=list(constraint_rows(rs));published=list(constraint_rows(rs,tight=False))
  self.assertGreater(fit[0][1][0],published[0][1][0])

 def test_entry_credit_cannot_meet_bonus_floor(self):
  r=record(30,499);r['payoutMultiplier']=60000
  self.assertFalse(allowed(r))
 def test_builder_refuses_existing_or_incompatible_output_before_writing(self):
  import tempfile
  from pathlib import Path
  from build_super_duration import build
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)
   with self.assertRaises(ValueError):build(root,root)
   with self.assertRaises(ValueError):build(root,root/'out')
   self.assertFalse((root/'out').exists())

 def test_snapshot_never_overlays_validated_engine_with_legacy_canonical_files(self):
  import tempfile
  from pathlib import Path
  from build_super_duration import capture_extensions
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)
   (root/'gates_math.py').write_text('legacy engine')
   (root/'super_duration.py').write_text('policy')
   self.assertEqual(capture_extensions(root),{'super_duration.py':b'policy'})

if __name__=='__main__':unittest.main()
