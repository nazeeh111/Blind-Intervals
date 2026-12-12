"""Run public-data checks if retrieved. The synthetic and DP checks are offline."""
from itertools import product
from pathlib import Path
import unittest

import numpy as np

from blindintervals import events
from blindintervals.archives import FILES, blob, manifest, verified
from blindintervals.design import width_at, plan
from blindintervals.policy import recommend_weather
from blindintervals.weather import weather_plan, weather_schedule, predictive
from blindintervals.references import metec, load_meters
from blindintervals.study import reference_stress

RAW=Path("work/raw")


class Weather(unittest.TestCase):
    def test_recovery_and_dependence(self):
        self.assertAlmostEqual(predictive(0,0,.35,.25,.95),.705)
        self.assertLess(predictive(1,0,.35,.25,.95),.705)
        self.assertGreater(predictive(1,1,.35,.25,.95),.705)
        for block in [1,2,3]:
            n=6
            k=4
            w=weather_plan(n,k,3,19,block)
            states=np.asarray(list(product([False,True],repeat=n)),bool)
            masks=weather_schedule(states,k,w,block)
            for avail,mask in zip(states,masks):
                seq="".join("S" if yes else "X" for yes in avail[mask])
                taken,remaining=recommend_weather(n,k,3,19,seq,block=block)
                self.assertIsNone(remaining)
                self.assertEqual(taken,list(np.flatnonzero(mask)))
                self.assertEqual(recommend_weather(n,k,3,19,seq[:2],block=block),
                                 (taken[:2],taken[2]))
            probs=[]
            for x in states:
                weight=1.
                for i in range(0,n,block):
                    obs=x[i:i+block]
                    m=obs.sum()
                    weight*=sum(prior*p**m*(1-p)**(len(obs)-m)
                                for prior,p in [(.35,.25),(.65,.95)])
                probs.append(weight)
            self.assertAlmostEqual(sum(probs),1)
            self.assertAlmostEqual(sum(v*width_at(x&m,3,19) for v,x,m in zip(probs,states,masks)),
                                   w.expected[k])
            if block==1:
                self.assertAlmostEqual(w.expected[k],plan(n,k,.705,3,19).expected[k])
            for i in range(n):
                toggled=states.copy()
                toggled[:,i:]=~toggled[:,i:]
                alt=weather_schedule(toggled,k,w,block)
                np.testing.assert_array_equal(alt[:,:i+1],masks[:,:i+1])

    def test_status_rules(self):
        self.assertEqual(events.classify(0,2),"FP")
        self.assertEqual(events.classify(20,None),"response_unknown")
        self.assertEqual(events.classify(None,0),"truth_unknown")
        self.assertEqual(events.classify(20,0),"FN")
        self.assertEqual(events.classify(0,0),"TN")
        self.assertEqual(events.classify(20,10),"TP")
        self.assertEqual(blob(b"test content\n"),"d670460b4b4aece5915caf5c68d12f560a9fe3e4")


@unittest.skipUnless((RAW/"satellites22.csv").exists(),"optional archived inputs")
class RealInputs(unittest.TestCase):
    def test_archive_consistency(self):
        for name,(_,sha) in FILES.items():
            verified(RAW/name,sha)
        data=events.analyze(RAW)
        self.assertEqual(data["satellite_2021"]["counts"],dict(TP=32,NT=4,FN=4,FR=6,TN=3))
        self.assertEqual(data["satellite_2021"]["positive_events"],14)
        self.assertEqual(data["satellite_2021"]["blank_events"],1)
        self.assertEqual(data["satellite_2022"]["valid"],115)
        self.assertEqual(data["satellite_2022_direct_ch4"]["valid"],94)
        self.assertEqual(data["satellite_2022"]["counts"]["response_unknown"],3)
        self.assertEqual(data["satellite_2022"]["counts"]["FN"],43)
        self.assertEqual(data["satellite_2022"]["events_mixed"],14)
        groups=data["satellite_2022"]["satellite_day_sensitivity"]
        self.assertEqual((groups["any_positive"],groups["positive"],groups["blanks"]),(18,25,11))
        self.assertEqual(data["published_counts"]["valid"],1750)

    @unittest.skipUnless(Path("work/blocks/10_10.json").exists(),"prepare the meter blocks first")
    def test_meter_clock(self):
        for day,sha in manifest().items():
            verified(RAW/(day+".csv"),sha)
        parts,info=load_meters()
        self.assertEqual((info["rows"],info["usable"]),(713975,396251))
        self.assertEqual(info["above_2000_by_date"],{"10_28":3,"11_03":7})
        self.assertEqual(info["above_2000_15s"],0)
        self.assertGreater(info["all_peak"],2800)
        self.assertEqual([info[k]["blocks"] for k in ["900_10","900_11","3600_all"]],[61,186,16])
        self.assertTrue(set(parts["900_10"]["groups"]).isdisjoint(parts["900_11"]["groups"]))
        for x in parts.values():
            a,b=reference_stress(x,1)
            m=x["y"].mean(1)*x["hours"]
            self.assertTrue(np.all((a<=m)&(m<=b)))
        # Independent rectangle integration directly on the 1 Hz raw archive.
        import csv
        with open(RAW/"10_10.csv") as f:
            first=[r for r in csv.DictReader(f)
                   if "2022-10-10 17:15:00"<=r["datetime_utc"]<"2022-10-10 17:30:00"]
        self.assertEqual(len(first),900)
        self.assertTrue(all(r["data_qc"]=="0" for r in first))
        self.assertAlmostEqual(sum(float(r["methane_kgh"]) for r in first)/3600,
                               parts["900_10"]["y"][0].mean()*.25)

    @unittest.skipUnless((RAW/"stanford17"/"README.md").exists(),"optional version 17")
    def test_stanford_selected(self):
        from blindintervals.stanford import audit
        s=audit(RAW/"stanford17")
        self.assertEqual((s["team_reports"],s["bands"],s["disjoint"]),(13,12,4))
        for code in s["phase_notebooks"].values():
            self.assertEqual((code["output_cells"],len(code["outcome_fields"])),(0,8))
            self.assertTrue(code["uses_external_reports"])
        checks=s["emit_meter"]["lag_checks"]
        self.assertEqual(checks["lag_0_300"]["n"],301)
        self.assertLess(abs(checks["lag_0_300"]["delta"]),1e-8)
        self.assertGreater(abs(checks["lag_1_300"]["delta"]),.01)

    def test_metec(self):
        for year,days,kept,short in [(2022,103,48,93),(2023,78,27,92)]:
            data,a=metec(RAW,year)
            self.assertEqual((a["days"],a["days_consistent"],a["count_mismatch"]),
                             (days,kept,short))
            self.assertAlmostEqual(a["mass_kg"],data["y"].sum()*.4,places=6)
            if year==2023:
                self.assertEqual(int((data["rawpeak"]>6.39486).sum()),21)
                self.assertEqual(int((data["y"].max(1)>6.39486).sum()),19)


if __name__=="__main__":
    unittest.main()
