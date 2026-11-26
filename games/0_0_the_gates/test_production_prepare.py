import unittest,tempfile,shutil,json,sqlite3
from pathlib import Path
import production_prepare as p
ENGINE=Path('/Users/simeonhristov/Documents/GitHub/math-sdk/games/0_0_the_gates_v14/library-v14-proposed-20261102/source_snapshot')
SOURCE=Path('/Users/simeonhristov/Documents/GitHub/math-sdk/games/0_0_the_gates_v12/library-v12-2-option-b-500k-mystery400k-20261024')
class PrepareTests(unittest.TestCase):
 def test_retained_real_super_is_legal_shared_and_resumable(self):
  with tempfile.TemporaryDirectory()as d:
   stage=Path(d);shutil.copytree(ENGINE,stage/'source_snapshot')
   p.initialize(stage)
   lines=iter(p.frames(SOURCE/'mode_pools/BASE/pools/super.jsonl.zst'))
   rows=[(i,next(lines).encode())for i in range(8)]
   done=Path(p.process_chunk(('super',0,0,rows)));before=done.read_bytes()
   proof=json.loads(before);metadata=json.loads((done.parent/'00-0000000.metadata.json').read_text())
   self.assertGreater(len(metadata),0)
   books=[json.loads(x)for x in p.frames(done.parent/'00-0000000.jsonl.zst')]
   variants=[json.loads(x)for x in p.frames(done.parent/'00-0000000.feature.jsonl.zst')]
   self.assertEqual(len(books),len(variants))
   for b,v,r in zip(books,variants,metadata):
    p.ENGINE.validate_book(b);p.ENGINE.validate_book(v)
    self.assertEqual(p.ENGINE.bonus_plan_digest(b),r['record']['generation']['sharedPlanDigest'])
    self.assertEqual(v['generation']['sharedPlanDigest'],b['generation']['sharedPlanDigest'])
   self.assertEqual(p.process_chunk(('super',0,0,rows)),str(done));self.assertEqual(done.read_bytes(),before)
   changed=[(i,line+b' ')for i,line in rows]
   with self.assertRaises(ValueError):p.process_chunk(('super',0,0,changed))
 def test_all_zstd_frames_are_consumed(self):
  import zstandard as z
  with tempfile.TemporaryDirectory()as d:
   f=Path(d)/'two.zst';f.write_bytes(z.ZstdCompressor().compress(b'first\n')+z.ZstdCompressor().compress(b'second\n'))
   self.assertEqual(list(p.frames(f)),['first\n','second\n'])
 def test_natural_base_core_excludes_maximum_anchors(self):
  from types import SimpleNamespace
  from unittest.mock import Mock
  old_stage,old_engine=p.STAGE,p.ENGINE
  try:
   with tempfile.TemporaryDirectory()as d:
    p.STAGE=Path(d);p.ENGINE=SimpleNamespace(validate_book=Mock(side_effect=AssertionError('Must reject before replay')))
    line=json.dumps({'triggerTier':None,'payoutMultiplier':2500000}).encode()
    done=Path(p.process_chunk(('base',0,0,[(0,line)])));proof=json.loads(done.read_text())
    self.assertEqual(proof['accepted'],0);self.assertEqual(proof['rejected']['baseMaximum'],1)
    p.ENGINE.validate_book.assert_not_called()
  finally:p.STAGE,p.ENGINE=old_stage,old_engine
if __name__=='__main__':unittest.main()
