"""Cross-check exact solutions without a numerical optimizer."""
from fractions import Fraction as F
from itertools import product
from random import Random
import json
import unittest

from blindintervals.certificates import Infeasible, geometry, lipschitz, windows
from blindintervals.reconstruct import solve, verify
from blindintervals.witnesses import audit


class Certificates(unittest.TestCase):
    def test_fixture_roundtrip(self):
        case = {"hours": 12, "points": [[1, 2, 2], [4, 5, 5], [9, 1, 1]],
                "slope": 2, "target": 36}
        result = json.loads(json.dumps(solve(case), default=str))
        self.assertEqual([verify(case, result[k]) for k in ("lower", "upper", "target")],
                         [F(119, 8), F(435, 8), 36])
        result["lower"]["knots"][1][1] = "0"
        with self.assertRaises(ValueError):
            verify(case, result["lower"])

    def test_decimal_input(self):
        cases = [
            {"hours":1,"points":[[0,0.1,0.1]],"slope":2},
            {"hours":0.1,"points":[[0.05,0.3,0.3]],"slope":0.25,"cap":None,
             "target":0.03},
            {"hours":0.1,"points":[[0.02,0.3,0.3]],"cap":0.3,
             "windows":[[0,0.05,0.01,0.01]],"target":0.02},
        ]
        for case in cases:
            serialized=json.loads(json.dumps(solve(case),default=str))
            for h in serialized.values():
                if h is not None:
                    self.assertEqual(verify(case,h),F(h["kg"]))

    def test_examples(self):
        with open("examples.json") as f:
            inputs = json.load(f)
        with open("results/histories.json") as f:
            expected = json.load(f)
        self.assertEqual(set(inputs), set(expected))
        for k, example in inputs.items():
            self.assertEqual(json.loads(json.dumps(solve(example), default=str)), expected[k])
            for trace in expected[k].values():
                if trace is not None:
                    verify(example, trace)

    def test_no_anchor_and_singletons(self):
        pts = [(1, 5, 5), (2, 0, 0)]
        self.assertEqual(windows(3, points=pts).totals, (0, None))
        self.assertEqual(windows(3, points=pts, cap=6).totals, (0, 18))
        self.assertEqual(lipschitz(3, [], 0).totals, (0, None))
        self.assertEqual(lipschitz(3, [], 2, 5).totals, (0, 15))
        self.assertEqual(lipschitz(2, [(1, 2, None)], 1).witness(100).total, 100)
        self.assertEqual(lipschitz(3, [(1, 2, 3)], 0).totals, (6, 9))
        self.assertEqual(lipschitz(3, [(1, 0, 0)], 1).totals, (0, F(5, 2)))

    def test_conflicts(self):
        for p in [[(1, 2, 2), (1, 3, 4)], [(1, 1, 2), (3, 5, 8)],
                  [(1, 2, 1)], [(1, -2, -1)], [(0, 10, 10)]]:
            with self.assertRaises(Infeasible):
                lipschitz(4, p, 1, cap=9)
        with self.assertRaises(Infeasible):
            windows(4, [(1, 3, 5, 6), (1, 4, 0, 4)])
        with self.assertRaises(Infeasible):
            windows(4, [(0, 2, 6, 8)], cap=2)
        with self.assertRaises(Infeasible):
            windows(4, points=[(3, 5, 5)], cap=4)
        for t in (-1, 5, "nan", "inf"):
            with self.assertRaises(ValueError):
                lipschitz(4, [(t, 2, 2)], 2)
        with self.assertRaises(ValueError):
            lipschitz(2, [], -1)

    def test_against_all_cones(self):
        rng = Random(47)
        for _ in range(70):
            T = 9
            L = rng.randrange(5)
            cap = rng.randrange(1, 10)
            y = [rng.randrange(cap+1)]
            for _ in range(T):
                y.append(max(0, min(cap, y[-1] + rng.randint(-L, L))))
            pts = [(t, y[t]-rng.randrange(4), y[t]+rng.randrange(4))
                   for t in rng.choices(range(T+1), k=7)]
            result = lipschitz(T, pts, L, cap)
            case = dict(hours=T, points=pts, slope=L, cap=cap)
            audit({'random': case}, {'random': solve(case)})
            for t in {F(i, 3) for i in range(3*T+1)} | {
                    k[0] for h in (result.lower, result.upper) for k in h.knots}:
                self.assertEqual(result.lower.at(t), max([0]+[a-L*abs(t-s) for s,a,b in pts]))
                self.assertEqual(result.upper.at(t), min([cap]+[b+L*abs(t-s) for s,a,b in pts]))
            a,b = result.totals
            self.assertEqual(result.witness((a+b)/2).total, (a+b)/2)

    def test_exhaustive_cells(self):
        rng = Random(27)
        cells = list(product(range(4), repeat=4))
        for _ in range(60):
            obs = []
            for _ in range(4):
                a,b = sorted(rng.sample(range(5), 2))
                lo = rng.randrange(5)
                obs.append((a,b,lo,lo+rng.randrange(5)))
            brute = [sum(v) for v in cells
                     if all(lo <= sum(v[a:b]) <= hi for a,b,lo,hi in obs)]
            if brute:
                bds = windows(4, obs, cap=3)
                case = dict(hours=4, points=[], windows=obs, cap=3)
                audit({'cells': case}, {'cells': solve(case)})
                self.assertEqual(bds.totals, (min(brute), max(brute)))
                for w in [bds.lower, bds.upper, bds.witness(F(sum(bds.totals),2))]:
                    self.assertTrue(all(l <= w.mass(a,b) <= h for a,b,l,h in obs))
            else:
                with self.assertRaises(Infeasible):
                    windows(4, obs, cap=3)

    def test_sharp_design_and_gaps(self):
        for n in range(1, 12):
            times = [F(2*i+1, 2*n) for i in range(n)]
            self.assertEqual(geometry(1, times), F(1, 4*n))
            lo, hi = lipschitz(1, [(t, 4, 4) for t in times], 3).totals
            self.assertEqual(hi-lo, F(3, 2*n))
        obs = [(0, 3, 7, 7), (4, 5, 1, 2), (3, 4, 5, None)]
        self.assertEqual(windows(5, obs).totals, (13, None))
        self.assertEqual(windows(5, obs, target=10**9).totals, (10**9, 10**9))
        self.assertEqual(windows(5, obs+[(2, 5, 6, 8)]).totals, (13, 15))


if __name__ == "__main__":
    unittest.main()
