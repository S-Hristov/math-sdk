import unittest,itertools,numpy as np
from scipy.sparse import csr_matrix
from production_solver import active_rows,solve_capped
class BoxTests(unittest.TestCase):
 def test_dropped_rows_hold_at_every_box_corner(self):
  A=csr_matrix([[1.,0.],[0.,1.],[-1.,2.],[3.,-4.]])
  lower=np.array([.1,.2]);upper=np.array([.5,.8]);b=np.array([1.,.4,2.,.9]);kept=set(active_rows(A,b,lower,upper))
  for corner in itertools.product(*zip(lower,upper)):
   values=A@np.array(corner)
   for i in set(range(4))-kept:self.assertLessEqual(values[i],b[i])
 def test_solver_preserves_full_matrix_and_equalities(self):
  A=csr_matrix([[1.,0.],[0.,1.],[-1.,0.]]);b=np.array([.8,.8,-.2]);E=csr_matrix([[1.,1.]]);d=np.array([1.])
  p,r=solve_capped(A,b,E,d,set(),10000,log=lambda *a,**k:None)
  self.assertAlmostEqual(sum(p),1);self.assertTrue(np.all(A@p<=b+1e-8));self.assertTrue(r['allOriginalRowsRevalidated'])
 def test_unknown_is_not_an_infeasibility_certificate(self):
  from unittest.mock import patch
  from types import SimpleNamespace
  unknown=SimpleNamespace(success=False,status=4,message='Unknown')
  success=SimpleNamespace(success=True,status=0,message='Optimal',x=np.ones(20))
  A=csr_matrix((0,20));b=np.array([]);E=csr_matrix(np.ones((1,20)));d=np.array([1.])
  with patch('production_solver.linprog',side_effect=[unknown,success,unknown])as lp:
   p,r=solve_capped(A,b,E,d,set(),10000,log=lambda *a,**k:None)
  self.assertEqual(r['minimaxCeilingLower'],.05)
  self.assertEqual(r['minimaxCeilingUpper'],.2)
  self.assertFalse(r['objectiveOptimalityCertified'])
  self.assertEqual(r['refinementStop'],'Unknown')
  self.assertTrue(np.allclose(p,np.full(20,.05)))
  self.assertEqual(lp.call_args.kwargs['options']['run_crossover'],'off')
if __name__=='__main__':unittest.main()
