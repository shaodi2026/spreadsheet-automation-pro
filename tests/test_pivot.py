import unittest
from spreadsheet_automation_pro.pivot import group_aggregate, pivot_table, top_n
ROWS=[{"region":"N","cat":"A","amt":"10"},{"region":"N","cat":"B","amt":"20"},{"region":"S","cat":"A","amt":"30"}]
class TestPivot(unittest.TestCase):
    def test_group_sum(self):
        h,out=group_aggregate(ROWS,["region"],{"amt":"sum"})
        d={r["region"]:r["amt_sum"] for r in out}; self.assertEqual(d["N"],30); self.assertEqual(d["S"],30)
    def test_group_avg(self):
        h,out=group_aggregate(ROWS,["region"],{"amt":"avg"})
        d={r["region"]:r["amt_avg"] for r in out}; self.assertEqual(d["N"],15)
    def test_group_count(self):
        h,out=group_aggregate(ROWS,["region"],{"amt":"count"})
        d={r["region"]:r["amt_count"] for r in out}; self.assertEqual(d["N"],2)
    def test_pivot(self):
        h,out=pivot_table(ROWS,"region","cat","amt")
        n=[r for r in out if r["region"]=="N"][0]; self.assertEqual(n["A"],10); self.assertEqual(n["B"],20)
    def test_top_n(self):
        h,out=group_aggregate(ROWS,["region"],{"amt":"sum"})
        top=top_n(out,"amt_sum",1); self.assertEqual(len(top),1)
    def test_min_max(self):
        h,out=group_aggregate(ROWS,["region"],{"amt":"max"})
        d={r["region"]:r["amt_max"] for r in out}; self.assertEqual(d["N"],20)
if __name__=="__main__": unittest.main()
