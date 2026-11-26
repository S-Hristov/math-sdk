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
if __name__=='__main__':unittest.main()
