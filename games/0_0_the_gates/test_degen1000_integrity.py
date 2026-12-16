"""Independent corruption checks for the new mode; production books not mutated."""
import subprocess,sys,unittest
from pathlib import Path
class ReplayIntegrity(unittest.TestCase):
 def test_gate_cap_gravity_and_single_spin_contract_fail_closed(self):
  root=Path(__file__).parent.resolve()
  code=r'''
import sys,copy
from pathlib import Path
root=Path(sys.argv[1]);sys.path[:0]=[str(root/'degen-staging/source_snapshot'),str(root)]
from degen1000 import generate,validate
books=[generate(i)for i in range(250)]
gate=next(b for b in books if any(e['type']=='gateReward'for e in b['events']))
tumble=next(b for b in books if any(e['type']=='tumbleRemove'for e in b['events']))
mutations=[]
b=copy.deepcopy(gate);next(e for e in b['events']if e['type']=='gateReward')['previousMultiplier']=1;mutations.append(b)
b=copy.deepcopy(gate);next(e for e in b['events']if e['type']=='gateReward')['reward']['kind']='multiplyMultiplier';mutations.append(b)
b=copy.deepcopy(gate);next(e for e in b['events']if e['type']=='gateOpen')['cascadeIndex']=2;mutations.append(b)
b=copy.deepcopy(tumble);next(e for e in b['events']if e['type']=='reveal'and e['cascadeIndex']>0)['movements']=[];mutations.append(b)
b=generate(0);b['events']=[e for e in b['events']if e['type']!='maxWin'];[e.update(index=i)for i,e in enumerate(b['events'])];mutations.append(b)
b=generate(2);b['events'][0]['freeSpin']=1;mutations.append(b)
b=generate(1);b['events'][-1]['type']='freeSpinTrigger';mutations.append(b)
for i,b in enumerate(mutations):
 try:validate(b);raise AssertionError('Accepted malformed contract:'+str(i))
 except ValueError:pass
print('PASS7 additional Gate/geometry/cap/bonus corruptions')
'''
  p=subprocess.run([sys.executable,'-c',code,str(root)],text=True,capture_output=True)
  self.assertEqual(p.returncode,0,p.stdout+p.stderr)
if __name__=='__main__':unittest.main()
