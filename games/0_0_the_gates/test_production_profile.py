import copy,unittest
from production_profile import PROFILE_100K,PROFILE_MYSTERY,minimum_records
from production_reduce import COUNTS,MODE_COUNTS,select_indices
class ProfileTests(unittest.TestCase):
 def plan(self):return{'buildProfile':PROFILE_100K,'minimumBooksPerMode':100000,'poolCounts':COUNTS,'modeCounts':MODE_COUNTS}
 def test_corrected_mystery_has_no_normal_support(self):
  p=self.plan();p['buildProfile']=PROFILE_MYSTERY;p['poolCounts']={**p['poolCounts'],'mystery_none':20000};p['modeCounts']={**p['modeCounts'],'MYSTERY_EXTREME':140000}
  self.assertEqual(minimum_records(p),100000)
  p['modeCounts']['MYSTERY_EXTREME']=220000
  with self.assertRaises(ValueError):minimum_records(p)
 def test_original_floor_still_accepted(self):
  p={'minimumBooksPerMode':500000,'modeCounts':{k:500000 for k in MODE_COUNTS}}
  self.assertEqual(minimum_records(p),500000)
 def test_reduced_volume_is_explicit(self):self.assertEqual(minimum_records(self.plan()),100000)
 def test_cannot_silently_lower_old_floor(self):
  p=self.plan();del p['buildProfile']
  with self.assertRaises(ValueError):minimum_records(p)
 def test_shared_counts_not_fake_exact100k(self):
  p=copy.deepcopy(self.plan());p['modeCounts']['MYSTERY']=100000
  with self.assertRaises(ValueError):minimum_records(p)
 def test_selection_unique_stable_and_keeps_anchors(self):
  rows=[{'poolId':i,'payoutMultiplier':2500000 if i==19 else i*5,'has1000Reward':i==18,'eventDigest':str(i),'generation':{},'triggerTier':None}for i in range(20)]
  a=select_indices(rows,10,'normal');self.assertEqual(a,select_indices(rows,10,'normal'));self.assertEqual(len(a),10);self.assertTrue({18,19}<=set(a))
 def test_selection_fails_for_bad_base_anchor(self):
  rows=[{'poolId':0,'payoutMultiplier':2500000,'has1000Reward':False}]
  with self.assertRaises(ValueError):select_indices(rows,1,'base')
if __name__=='__main__':unittest.main()
