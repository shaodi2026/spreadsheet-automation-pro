import unittest, tempfile, os
from spreadsheet_automation_pro.report import compare_report, format_report
from spreadsheet_automation_pro.schedule import cron_expression, windows_task_xml, create_task_file, run_task
from spreadsheet_automation_pro.io_utils import write_csv
class TestReport(unittest.TestCase):
    def test_compare(self):
        before=[{"a":"1"},{"a":""}]; after=[{"a":1}]
        rep=compare_report(["a"],before,["a"],after,[{"step":"dedupe","affected":1,"rows_after":1}])
        self.assertEqual(rep["rows_before"],2); self.assertEqual(rep["rows_after"],1)
        self.assertIn("a",rep["null_rate_changes"])
    def test_format(self):
        rep=compare_report(["a"],[{"a":"1"}],["a"],[{"a":"1"}],[])
        self.assertIn("Rows:",format_report(rep))
    def test_cron(self): self.assertEqual(cron_expression("daily",9,0),"0 9 * * *")
    def test_cron_weekly(self): self.assertEqual(cron_expression("weekly",8,30,1),"30 8 * * 1")
    def test_windows_xml(self): self.assertIn("<Task",windows_task_xml("T","python"))
    def test_run_task(self):
        with tempfile.TemporaryDirectory() as d:
            inp=os.path.join(d,"in.csv"); out=os.path.join(d,"out.csv"); task=os.path.join(d,"task.json")
            write_csv(inp,["id","v"],[{"id":"1","v":"a"},{"id":"1","v":"a"}])
            create_task_file(task,inp,out,{"dedupe_key":"id"})
            res=run_task(task); self.assertEqual(res["rows_out"],1)
if __name__=="__main__": unittest.main()
