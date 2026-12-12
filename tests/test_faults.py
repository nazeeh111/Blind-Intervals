import unittest
from blindintervals.certificates import Infeasible, windows
from blindintervals.faults import compatible, Report


class Faults(unittest.TestCase):
    def test_gap_in_mass_set(self):
        readings=[Report(0,2,2,"detection"),Report(1,8,8,"detection"),
                  Report(1,0,0,"unavailable")]
        with self.assertRaises(Infeasible):
            compatible(3,readings,slope=0)
        self.assertEqual(compatible(3,readings,false_alarms=1,slope=0),((6,6),(24,24)))
        self.assertEqual(compatible(3,readings,false_alarms=2,slope=0),((0,None),))
        self.assertEqual(compatible(3,readings,false_alarms=1,cap=9),((0,27),))

    def test_negative_and_absence(self):
        readings=[Report(0,0,3,"negative"),Report(2,0,0,"unavailable")]
        self.assertEqual(compatible(4,readings,slope=1),((0,20),))
        self.assertEqual(compatible(4,readings,misses=1,slope=1),((0,None),))
        self.assertEqual(compatible(4,readings,false_alarms=20,slope=1),((0,20),))
        with self.assertRaises(ValueError):
            compatible(4,readings,misses=-1)

    def test_unbounded_witness(self):
        obs=[(0,2,6,8),(2,5,4,None),(4,5,2,3)]
        for m in (10,20,10**11):
            h=windows(5,obs,points=[(3,97,97)]).witness(m)
            self.assertEqual(h.at(3),97)
            self.assertEqual(h.total,m)
            self.assertTrue(all(a<=h.mass(s,t) and (b is None or h.mass(s,t)<=b)
                                for s,t,a,b in obs))
