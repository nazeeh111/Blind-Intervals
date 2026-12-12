from itertools import combinations, product
import unittest

import numpy as np

from blindintervals.design import bounds, envelopes, plan, reported, schedule, width_at
from blindintervals.policy import expected_static, recommend
from blindintervals.simulation import observe, synthetic
from blindintervals.statistics import metrics, radius, readout
from blindintervals.study import STRATEGIES


def brute(n, start, k, history, p, D, C, e):
    if k==0:
        return width_at(history,D,C,e)
    def next_value(j, ok):
        state=history.copy()
        state[j]=ok
        return brute(n,j+1,k-1,state,p,D,C,e)
    return min(p*next_value(j,True)+(1-p)*next_value(j,False)
               for j in range(start,n-k+1))


class Design(unittest.TestCase):
    def test_dp_and_static_exhaustive(self):
        # Enumerate admissible policies, dropping all information at failed visits.
        for n,k in ((4,2),(5,3),(5,5),(7,3)):
            for p in (0.,.4,1.):
                for D,C,e in ((2,17,0),(5,9,1),(0,7,.25)):
                    reference=brute(n,0,k,np.zeros(n,bool),p,D,C,e)
                    pi=plan(n,k,p,D,C,e)
                    self.assertAlmostEqual(reference,pi.expected[k])
                    total=0
                    for x in product((0,1),repeat=k):
                        states="".join("S" if v else "X" for v in x)
                        tr,next_slot=recommend(n,k,p,D,C,e,states)
                        self.assertIsNone(next_slot)
                        self.assertEqual(tr,sorted(set(tr)))
                        obs=np.zeros(n,bool)
                        obs[tr]=x
                        total+=p**sum(x)*(1-p)**(k-sum(x))*width_at(obs,D,C,e)
                    self.assertAlmostEqual(total,reference)
                    for random in (False,True):
                        grids=(list(combinations(range(n),k)) if random else
                              [[int((j+.5)*n/k) for j in range(k)]])
                        total=0.
                        for grid in grids:
                            for x in product((0,1),repeat=k):
                                obs=np.zeros(n,bool)
                                obs[list(grid)]=x
                                total+=p**sum(x)*(1-p)**(k-sum(x))*width_at(obs,D,C,e)
                        self.assertAlmostEqual(total/len(grids),
                                               expected_static(n,k,p,D,C,e,random))

    def test_bins_sharp(self):
        grid=np.array(list(product(range(5),repeat=4)))
        grid=grid[(np.abs(np.diff(grid)).max(1)<=2)]
        z=np.random.default_rng(47)
        for _ in range(80):
            low=z.integers(0,5,4)
            high=z.integers(0,5,4)
            choices=grid[np.all((grid>=low)&(grid<=high),axis=1)]
            l,h,bad=envelopes(low,high,2,4)
            self.assertEqual(bool(bad),len(choices)==0)
            if len(choices):
                np.testing.assert_array_equal(l,choices.min(axis=0))
                np.testing.assert_array_equal(h,choices.max(axis=0))
                self.assertEqual(l.sum(),choices.sum(axis=1).min())
                self.assertEqual(h.sum(),choices.sum(axis=1).max())
        for mask in product((0,1),repeat=5):
            a,b=bounds(*reported(np.repeat(10.,5),mask,1),5,3,20)
            self.assertAlmostEqual(float(b-a),width_at(mask,3,20,1))

    def test_no_peeking(self):
        rng=np.random.default_rng(17)
        for k in [1,4,8,12]:
            pi=plan(12,k,.7,2,10)
            varying=rng.random((4,12))>.25
            rates=4*rng.random((4,12))
            draw=rng.random((4,12))
            for strategy in STRATEGIES:
                def choice(a,b):
                    return schedule(strategy,a,b,k,draw,pi,2)
                ref=choice(varying,rates)
                np.testing.assert_array_equal(ref.sum(1),k)
                for t in range(12):
                    a,b=varying.copy(),rates.copy()
                    a[:,t:]=~a[:,t:]
                    b[:,t:]=5
                    np.testing.assert_array_equal(ref[:,:t+1],choice(a,b)[:,:t+1])

    def test_oracle_reference_and_extremes(self):
        # Exact linear interpolation with constant extrapolation, including ties.
        x=observe(synthetic(20,300),"dependent",493)
        mask=x.draws>.75
        valid,_,_,estimate=readout(x,mask)
        for i,v in enumerate(valid):
            want=np.mean(np.interp(np.arange(60),np.where(v)[0],x.scores[i,v]))*24 if v.any() else 0
            self.assertAlmostEqual(estimate[i],want)
        a,b=bounds(*reported(np.zeros((2,5)),np.zeros((2,5),bool)),5,3)
        self.assertTrue(np.all(np.isposinf(b)))
        self.assertTrue(np.all(a==0))
        with self.assertRaises(ValueError):
            envelopes([0],[np.nan],3)
        q=radius([0,1,2,3,4,5,6,7,8,9],[0,0,1,2,3,4,5,6,7,8])
        self.assertEqual(q,9)
        self.assertTrue(np.isinf(radius([1,2],[1,1])))
        m=metrics(np.full(4,4),np.array([3,5,np.nan,0]),np.array([5,7,np.nan,1]),np.zeros(4))
        self.assertEqual((m["excluded"],m["empty"],m["below_truth"],m["above_truth"]),(3,1,1,1))

    def test_isolate_loss_of_availability(self):
        cohort=synthetic(75,1251)
        exact=observe(cohort,"clustered",637)
        noisy=observe(cohort,"dependent",637)
        np.testing.assert_array_equal(exact.live,noisy.live)
        self.assertTrue((~exact.live).any())
        self.assertTrue(np.any(noisy.scores[noisy.live]!=noisy.y[noisy.live]))
        for mode in ("perfect","outages","clustered"):
            t=observe(cohort,mode,637)
            np.testing.assert_array_equal(t.scores[t.live],t.y[t.live])

    def test_too_few_calibration_histories(self):
        q=radius([1.,2.],[1,2])
        self.assertTrue(np.isposinf(q))
        lo,hi=reported([3.,7.],[True,False],q)
        np.testing.assert_array_equal(lo,[0,0])
        self.assertTrue(np.isposinf(hi).all())
        self.assertEqual(bounds(lo,hi,4.,3.,9.),(0,36))
        self.assertTrue(np.isposinf(bounds(lo,hi,4.,3.)[1]))
        with self.assertRaises(ValueError):
            reported([2.],[True],-1)
        with self.assertRaises(ValueError):
            reported([float("nan")],[True])

    def test_generated_premise(self):
        y=synthetic(300,10)["y"]
        self.assertTrue((y>=0).all() and (y<=100).all())
        self.assertLessEqual(np.max(abs(np.diff(y))),8+1e-10)
        self.assertGreater(np.max(abs(np.diff(synthetic(300,10,True)["y"]))),8)


if __name__=="__main__":
    unittest.main()
