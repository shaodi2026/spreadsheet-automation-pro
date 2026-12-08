import unittest
from spreadsheet_automation_pro.merge import merge_tables
class TestMerge(unittest.TestCase):
    def test_inner(self):
        t1=(["id","name"],[{"id":"1","name":"A"},{"id":"2","name":"B"}])
        t2=(["id","amt"],[{"id":"2","amt":"20"},{"id":"3","amt":"30"}])
        h,r=merge_tables([t1,t2],"id","inner")
        self.assertEqual(len(r),1); self.assertEqual(r[0]["name"],"B")
    def test_left(self):
        t1=(["id","name"],[{"id":"1","name":"A"},{"id":"2","name":"B"}])
        t2=(["id","amt"],[{"id":"2","amt":"20"}])
        h,r=merge_tables([t1,t2],"id","left")
        self.assertEqual(len(r),2); self.assertEqual(r[0]["amt"],"")
    def test_outer(self):
        t1=(["id","name"],[{"id":"1","name":"A"}]); t2=(["id","amt"],[{"id":"2","amt":"20"}])
        h,r=merge_tables([t1,t2],"id","outer"); self.assertEqual(len(r),2)
    def test_column_map(self):
        t1=(["ID","name"],[{"ID":"1","name":"A"}]); t2=(["id","amt"],[{"id":"1","amt":"10"}])
        h,r=merge_tables([t1,t2],"id","inner",column_maps=[{"ID":"id"},None])
        self.assertEqual(r[0]["amt"],"10")
    def test_conflict_suffix(self):
        t1=(["id","v"],[{"id":"1","v":"a"}]); t2=(["id","v"],[{"id":"1","v":"b"}])
        h,r=merge_tables([t1,t2],"id","inner",conflict="suffix")
        self.assertIn("v_2",h); self.assertEqual(r[0]["v_2"],"b")
    def test_conflict_error(self):
        t1=(["id","v"],[{"id":"1","v":"a"}]); t2=(["id","v"],[{"id":"1","v":"b"}])
        with self.assertRaises(ValueError): merge_tables([t1,t2],"id","inner",conflict="error")
    def test_conflict_first(self):
        t1=(["id","v"],[{"id":"1","v":"a"}]); t2=(["id","v"],[{"id":"1","v":"b"}])
        h,r=merge_tables([t1,t2],"id","inner",conflict="first"); self.assertEqual(r[0]["v"],"a")
if __name__=="__main__": unittest.main()
