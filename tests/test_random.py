import unittest, random
from spreadsheet_automation_pro.clean import clean_pipeline
from spreadsheet_automation_pro.pivot import group_aggregate
class TestRandom(unittest.TestCase):
    def test_dedupe_invariant(self):
        rng=random.Random(42)
        for trial in range(20):
            rows=[]
            for i in range(50):
                rows.append({"id":str(rng.randint(1,10)),"amt":str(rng.randint(1,100)),"region":rng.choice(["N","S"])})
            h,out,info=clean_pipeline(["id","amt","region"],rows,{"dedupe_key":"id","missing_strategy":"fill"})
            ids=[r["id"] for r in out]
            self.assertEqual(len(ids),len(set(ids)), f"dup keys trial {trial}")
    def test_total_conservation(self):
        rng=random.Random(7)
        for trial in range(20):
            rows=[{"region":rng.choice(["N","S","E"]),"amt":str(rng.randint(1,50))} for _ in range(40)]
            total=sum(float(r["amt"]) for r in rows)
            h,out=group_aggregate(rows,["region"],{"amt":"sum"})
            agg_total=sum(r["amt_sum"] for r in out)
            self.assertAlmostEqual(total,agg_total)
    def test_manual_truth(self):
        rows=[{"id":"1","amt":"$10"},{"id":"1","amt":"$10"},{"id":"2","amt":"$20"}]
        h,out,info=clean_pipeline(["id","amt"],rows,{"dedupe_key":"id","amount_cols":["amt"],"missing_strategy":"fill"})
        # manual truth: 2 rows, amounts 10 and 20
        self.assertEqual(len(out),2)
        amounts=sorted(float(r["amt"]) for r in out); self.assertEqual(amounts,[10.0,20.0])
    def test_no_missing_after_fill(self):
        rng=random.Random(99)
        rows=[{"id":str(i),"v": rng.choice(["","x","y"])} for i in range(30)]
        h,out,info=clean_pipeline(["id","v"],rows,{"missing_strategy":"fill","defaults":{"v":"filled"}})
        self.assertTrue(all(str(r["v"]).strip()!="" for r in out))
if __name__=="__main__": unittest.main()
