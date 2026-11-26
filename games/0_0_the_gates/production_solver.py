"""Bounded LP: discard only rows proven redundant by the current variable box.
All original rows are checked again; no math/risk constraint is relaxed.
"""
import time
import numpy as np
from scipy.optimize import linprog

def active_rows(A,b,lower,upper):
 positive=A.copy();positive.data=np.maximum(positive.data,0);positive.eliminate_zeros()
 maximum=np.asarray(A@lower+positive@(upper-lower)).ravel()
 margin=1e-7*np.maximum(1,np.abs(b))
 return np.flatnonzero(maximum>b-margin)

def solve_capped(A,b,E,d,fixed,total,*,relative_gap=.01,time_limit=900,log=print,fixed_weights=None):
 n=E.shape[1];floor=n/total;lower=np.full(n,floor)
 for i,w in (fixed_weights or {}).items():lower[i]=w*n/total
 low=max(1.,floor);high=max(2.,floor);best=None;trials=[]
 def trial(cap):
  upper=np.full(n,cap);upper[list(fixed)]=floor
  for i,w in (fixed_weights or {}).items():upper[i]=w*n/total
  ids=active_rows(A,b*n,lower,upper);started=time.monotonic()
  log(f'PRODUCTION LP n={n:,} activeRows={len(ids):,}/{A.shape[0]:,} bound={cap:g}',flush=True)
  result=linprog(np.zeros(n),A_ub=A[ids],b_ub=(b*n)[ids],A_eq=E,b_eq=d*n,
    bounds=np.column_stack((lower,upper)),method='highs-ipm',
    options={'time_limit':time_limit,'dual_feasibility_tolerance':1e-9,'primal_feasibility_tolerance':1e-9,'ipm_optimality_tolerance':1e-10})
  trials.append({'bound':cap,'activeRows':len(ids),'totalRows':A.shape[0],'status':int(result.status),'seconds':time.monotonic()-started})
  log('PRODUCTION LP '+str(trials[-1]),flush=True)
  if result.success:
   p=result.x/n
   if np.max(A@p-b,initial=0)>1e-8 or np.max(np.abs(E@p-d),initial=0)>1e-8:raise RuntimeError('Original full LP residual failed')
  return result
 for _ in range(30):
  result=trial(high)
  if result.success:best=result;break
  if result.status!=2:raise RuntimeError('Production LP stopped safely: '+result.message)
  low=high;high*=2
  if high>n:raise RuntimeError('Production LP infeasible under unchanged math constraints')
 if best is None:raise RuntimeError('Cannot bracket feasible production fit')
 stop=None
 for _ in range(40):
  if (high-low)/high<=relative_gap:break
  mid=(high+low)/2;result=trial(mid)
  if result.success:high=mid;best=result
  elif result.status==2:low=mid
  else:stop=result.message;break
 p=best.x/n
 if np.max(A@p-b,initial=0)>1e-8 or np.max(np.abs(E@p-d),initial=0)>1e-8:raise RuntimeError('Final original constraints failed')
 return p,{'solver':'production-redundant-box-rows-v1','allOriginalRowsRevalidated':True,'trials':trials,
   'minimaxCeilingLower':low/n,'minimaxCeilingUpper':high/n,'relativeObjectiveGap':(high-low)/high,'refinementStop':stop}
