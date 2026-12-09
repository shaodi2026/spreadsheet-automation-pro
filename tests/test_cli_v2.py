"""v2 CLI tests: join and sheet subcommands."""
import csv
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

from spreadsheet_automation_pro.cli import main
from spreadsheet_automation_pro.io_utils import write_csv, read_csv


class CliTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def path(self, name):
        return os.path.join(self.dir, name)

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()


class TestJoinCli(CliTestBase):
    def setUp(self):
        super().setUp()
        write_csv(self.path("l.csv"), ["id", "name"], [
            {"id": "1", "name": "ann"}, {"id": "2", "name": "bob"},
        ])
        write_csv(self.path("r.csv"), ["id", "city"], [
            {"id": "2", "city": "hz"}, {"id": "3", "city": "sh"},
        ])

    def test_join_full(self):
        code, out, _ = self.run_cli([
            "join", self.path("l.csv"), self.path("r.csv"),
            "--on", "id", "--how", "full", "-o", self.path("out.csv"),
        ])
        self.assertEqual(code, 0)
        h, rows = read_csv(self.path("out.csv"))
        self.assertEqual([r["id"] for r in rows], ["1", "2", "3"])
        self.assertIn("-> 3 rows", out)

    def test_join_left_on_right_on(self):
        write_csv(self.path("r2.csv"), ["OID", "city"], [{"OID": "1", "city": "hz"}])
        code, _, _ = self.run_cli([
            "join", self.path("l.csv"), self.path("r2.csv"),
            "--left-on", "id", "--right-on", "OID", "-o", self.path("out.csv"),
        ])
        self.assertEqual(code, 0)
        _, rows = read_csv(self.path("out.csv"))
        self.assertEqual(rows, [{"id": "1", "name": "ann", "city": "hz"}])

    def test_join_explosion_guard_exit_code(self):
        write_csv(self.path("dup.csv"), ["id", "x"],
                  [{"id": "1", "x": str(i)} for i in range(5)])
        write_csv(self.path("dup2.csv"), ["id", "y"],
                  [{"id": "1", "y": str(i)} for i in range(5)])
        code, _, err = self.run_cli([
            "join", self.path("dup.csv"), self.path("dup2.csv"),
            "--on", "id", "--max-group-product", "10", "-o", self.path("out.csv"),
        ])
        self.assertEqual(code, 2)
        self.assertIn("join error", err)


class TestSheetCli(CliTestBase):
    def test_sheet_evaluates_formulas(self):
        write_csv(self.path("grid.csv"), ["a", "b", "total"], [
            {"a": "10", "b": "20", "total": "=A1+B1"},
            {"a": "1", "b": "2", "total": "=SUM(A1:B2)"},
        ])
        code, out, _ = self.run_cli([
            "sheet", self.path("grid.csv"), "-o", self.path("out.csv"),
        ])
        self.assertEqual(code, 0)
        _, rows = read_csv(self.path("out.csv"))
        self.assertEqual(rows[0]["total"], "30")
        self.assertEqual(rows[1]["total"], "33")
        self.assertIn("Evaluated 2 formula cells", out)

    def test_sheet_reports_cycle(self):
        write_csv(self.path("grid.csv"), ["a", "b"], [
            {"a": "=B1+1", "b": "=A1+1"},
        ])
        code, out, _ = self.run_cli([
            "sheet", self.path("grid.csv"), "-o", self.path("out.csv"),
        ])
        self.assertEqual(code, 1)
        self.assertIn("cycle:", out)
        _, rows = read_csv(self.path("out.csv"))
        self.assertIn("#CYCLE!", rows[0]["a"])

    def test_sheet_parse_error_exit_code(self):
        write_csv(self.path("grid.csv"), ["a"], [{"a": "=A1+"}])
        code, _, err = self.run_cli([
            "sheet", self.path("grid.csv"), "-o", self.path("out.csv"),
        ])
        self.assertEqual(code, 2)
        self.assertIn("formula error", err)


if __name__ == "__main__":
    unittest.main()
