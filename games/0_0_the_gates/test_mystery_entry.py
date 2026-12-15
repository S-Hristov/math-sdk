import json,subprocess,sys,unittest
from pathlib import Path
class MysteryEntries(unittest.TestCase):
 def test_real_engine_entries_and_unchanged_bonus_plans(self):
  root=Path(__file__).parent.resolve()
  code=r"""
import sys,json,io,random
from pathlib import Path
import zstandard as z
root=Path(sys.argv[1]);sys.path[:0]=[str(root/'symbol-staging/source_snapshot'),str(root)]
import mystery_entry as m
from validate_gates_artifacts import validate_book
from shared_bonus import bonus_plan_digest
from experience import experience
from reward_contract import reward_metrics
from symbol_participation import symbol_metrics
for g in ['normal','super','hidden']:
 with (root/f'symbol-staging/pools/{g}.jsonl.zst').open('rb') as raw,z.ZstdDecompressor().stream_reader(raw)as d:
  for i,line in enumerate(io.TextIOWrapper(d)):
   old=json.loads(line);b=m.compile_bonus(old,i);validate_book(b);assert m.check_entry(b,'MYSTERY')==g
   assert bonus_plan_digest(old)==bonus_plan_digest(b)
   assert old['payoutMultiplier']==b['payoutMultiplier']
   assert experience(old['events'])==experience(b['events'])
   assert reward_metrics(old['events'])==reward_metrics(b['events'])
   assert symbol_metrics(old['events'])==symbol_metrics(b['events'])
   if g=='normal':
    try:m.check_entry(b,'MYSTERY_EXTREME');raise AssertionError('Normal accepted')
    except ValueError:pass
   if i>=49:break
for i in range(250):
 b=m.compile_none(i);validate_book(b);assert m.check_entry(b,'MYSTERY_EXTREME')=='none'
for keys in (2,3,4,5):
 for raw in(0,20,50,150):
  r,board=m.entry(keys,raw,(keys,raw));assert r.total==raw+{2:0,3:200,4:1000,5:5000}[keys]
  assert all(len([p for p in m.key_positions(board)if p['reel']==c])==1 for c in(0,1))
b=m.compile_none(1);b['events'][1]['anticipation']=[0]*6
try:m.check_entry(b,'MYSTERY_EXTREME');raise AssertionError('Missing tease accepted')
except ValueError:pass
print('Actual math replay PASS:150 retained bonus plans,250 unique no-bonus candidates,16 entry award combinations')
"""
  p=subprocess.run([sys.executable,'-c',code,str(root)],text=True,capture_output=True)
  self.assertEqual(p.returncode,0,p.stdout+p.stderr)
if __name__=='__main__':unittest.main()
