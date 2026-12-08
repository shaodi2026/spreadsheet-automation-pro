import unittest
from spreadsheet_automation_pro.clean import dedupe, handle_missing, normalize_date, normalize_amount, to_halfwidth, infer_and_convert, clean_pipeline
class TestClean(unittest.TestCase):
    def test_dedupe_row(self):
        rows=[{"a":"1"},{"a":"1"},{"a":"2"}]; out,rm=dedupe(rows); self.assertEqual(len(out),2); self.assertEqual(rm,1)
    def test_dedupe_key(self):
        rows=[{"id":"1","v":"a"},{"id":"1","v":"b"}]; out,rm=dedupe(rows,"id"); self.assertEqual(len(out),1)
    def test_missing_drop(self):
        out,aff=handle_missing([{"a":""},{"a":"x"}],["a"],"drop"); self.assertEqual(len(out),1)
    def test_missing_fill(self):
        out,aff=handle_missing([{"a":""}],["a"],"fill",{"a":"0"}); self.assertEqual(out[0]["a"],"0")
    def test_missing_mark(self):
        out,aff=handle_missing([{"a":""}],["a"],"mark"); self.assertEqual(out[0]["a"],"__MISSING__")
    def test_date(self): self.assertEqual(normalize_date("2026/01/02"),"2026-01-02")
    def test_amount(self): self.assertEqual(normalize_amount("$1,200.50"),"1200.50")
    def test_halfwidth(self): self.assertEqual(to_halfwidth("ＡＢ１２"),"AB12")
    def test_infer(self):
        rows=[{"n":"10","f":"1.5","s":"hi"},{"n":"20","f":"2.5","s":"yo"}]
        out,types,fails=infer_and_convert(rows,["n","f","s"])
        self.assertEqual(types["n"],"int"); self.assertEqual(out[0]["n"],10); self.assertEqual(types["f"],"float")
    def test_pipeline(self):
        h=["id","amt","date","email"]
        rows=[{"id":"1","amt":"$1,000","date":"2026/01/01","email":" A@B.COM "},{"id":"1","amt":"$1,000","date":"2026/01/01","email":" A@B.COM "},{"id":"2","amt":"","date":"2026/01/02","email":"c@d.com"}]
        h2,out,info=clean_pipeline(h,rows,{"dedupe_key":"id","amount_cols":["amt"],"date_cols":["date"],"email_cols":["email"],"missing_strategy":"fill","defaults":{"amt":"0"}})
        self.assertEqual(len(out),2); self.assertEqual(out[0]["email"],"a@b.com")
if __name__=="__main__": unittest.main()
