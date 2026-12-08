import unittest
from spreadsheet_automation_pro.validate import validate_rows
class TestValidate(unittest.TestCase):
    def test_not_empty(self):
        res=validate_rows([{"a":""}],[{"field":"a","type":"not_empty"}]); self.assertFalse(res["valid"]); self.assertEqual(res["violations"][0]["row"],1)
    def test_range(self):
        res=validate_rows([{"n":"150"}],[{"field":"n","type":"range","min":0,"max":100}]); self.assertFalse(res["valid"])
    def test_regex(self):
        res=validate_rows([{"e":"bad"}],[{"field":"e","type":"regex","pattern":r"@"}]); self.assertFalse(res["valid"])
    def test_unique(self):
        res=validate_rows([{"id":"1"},{"id":"1"}],[{"field":"id","type":"unique"}]); self.assertEqual(len(res["violations"]),1)
    def test_cross(self):
        res=validate_rows([{"start":"2026-01-02","end":"2026-01-01"}],[{"field":"end","type":"cross","op":">=","other_field":"start"}]); self.assertFalse(res["valid"])
    def test_cross_pass(self):
        res=validate_rows([{"start":"2026-01-01","end":"2026-01-02"}],[{"field":"end","type":"cross","op":">=","other_field":"start"}]); self.assertTrue(res["valid"])
    def test_strict_rejected(self):
        res=validate_rows([{"a":""},{"a":"x"}],[{"field":"a","type":"not_empty"}],strict=True)
        self.assertEqual(len(res["rejected"]),1); self.assertEqual(len(res["accepted"]),1)
if __name__=="__main__": unittest.main()
