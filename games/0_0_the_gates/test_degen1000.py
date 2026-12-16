import subprocess,sys,unittest
from pathlib import Path
class DegenBooks(unittest.TestCase):
 def test_generated_and_tampered_books(self):
  root=Path(__file__).parent.resolve()
  code=r'''
import sys,copy
from pathlib import Path
root=Path(sys.argv[1]);sys.path[:0]=[str(root/'mystery-staging/source_snapshot'),str(root)]
from degen1000 import generate,validate,MODE,COST,MULTIPLIER,RTP
seen=set();gates=0
for i in range(2000):
 b=generate(i);r=validate(b);assert r['eventDigest']not in seen;seen.add(r['eventDigest']);gates+=r['gates']
 assert b['events'][0]['multiplier']==1000 and b['freeGameWins']==0
assert gates>0
assert generate(0)['payoutMultiplier']==2500000
assert generate(1)['payoutMultiplier']==0
assert generate(2)['payoutMultiplier']==20000
assert generate(44)==generate(44)
for mutation in range(7):
 b=generate(2)
 if mutation==0:b['events'][0]['multiplier']=1
 elif mutation==1:b['events'][1]['board'][0][0]={'name':'KEY'}
 elif mutation==2:next(e for e in b['events']if e['type']=='cascadeWin')['wins'][0]['rawAmount']+=1
 elif mutation==3:next(e for e in b['events']if e['type']=='spinWin')['amount']+=1
 elif mutation==4:b['events'][-1]['amount']+=1
 elif mutation==5:b['payoutMultiplier']+=1
 else:b['events'][1]['index']=9
 try:validate(b);raise AssertionError('Mutation accepted:'+str(mutation))
 except ValueError:pass
print('PASS2000 deterministic unique real spins, zero/min/cap anchors, seven rejected corruptions')
'''
  p=subprocess.run([sys.executable,'-c',code,str(root)],text=True,capture_output=True)
  self.assertEqual(p.returncode,0,p.stdout+p.stderr)
if __name__=='__main__':unittest.main()
