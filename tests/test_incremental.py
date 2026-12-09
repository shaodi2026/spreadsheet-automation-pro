"""v2 incremental recalculation tests.

Core guarantees under test:
* editing a cell recomputes only its transitive dependents;
* the recomputed set reported matches the true affected set;
* incremental results equal full-recalculation results.
"""
import unittest

from spreadsheet_automation_pro.formula import Sheet, CellError


def build_chain(n):
    """A1 = 1, A2 = A1+1, ..., An = A(n-1)+1."""
    s = Sheet()
    cells = {"A1": 1}
    for i in range(2, n + 1):
        cells[f"A{i}"] = f"=A{i-1}+1"
    s.set_many(cells)
    return s


def build_diamond():
    """A1 feeds B1 and C1; both feed D1. E1 is independent."""
    s = Sheet()
    s.set_many({
        "A1": 2,
        "B1": "=A1*3",
        "C1": "=A1+10",
        "D1": "=B1+C1",
        "E1": 100,
        "F1": "=E1+1",
    })
    return s


class TestIncrementalBasics(unittest.TestCase):
    def test_chain_edit_recomputes_downstream_only(self):
        s = build_chain(10)
        report = s.set("A5", 100)  # A5 becomes a value; A6..A10 downstream
        self.assertEqual(report.recomputed, ["A6", "A7", "A8", "A9", "A10"])
        self.assertEqual(s.get("A10"), 105)

    def test_chain_head_edit_recomputes_all(self):
        s = build_chain(10)
        report = s.set("A1", 5)
        self.assertEqual(report.recomputed_count, 9)
        self.assertEqual(s.get("A10"), 14)

    def test_chain_tail_formula_edit_recomputes_itself_only(self):
        s = build_chain(10)
        report = s.set("A10", "=A9*10")
        self.assertEqual(report.recomputed, ["A10"])
        self.assertEqual(s.get("A10"), 90)

    def test_diamond_edit_skips_independent_branch(self):
        s = build_diamond()
        report = s.set("A1", 3)
        self.assertEqual(set(report.recomputed), {"B1", "C1", "D1"})
        self.assertNotIn("F1", report.recomputed)
        self.assertEqual(s.get("D1"), 9 + 13)

    def test_unrelated_edit_recomputes_nothing_downstream(self):
        s = build_diamond()
        report = s.set("Z9", 1)
        self.assertEqual(report.recomputed, [])

    def test_changed_report(self):
        s = build_chain(5)
        report = s.set("A1", 1)  # same value: recomputed but unchanged
        self.assertEqual(report.recomputed_count, 4)
        self.assertEqual(report.changed, [])
        report = s.set("A1", 2)
        self.assertEqual(set(report.changed), {"A2", "A3", "A4", "A5"})

    def test_affected_by_matches_recomputed(self):
        s = build_diamond()
        affected = s.affected_by("A1")
        report = s.set("A1", 7)
        self.assertEqual(set(report.recomputed), affected)

    def test_batch_edit_recomputes_union_once(self):
        s = build_diamond()
        report = s.set_many({"A1": 1, "E1": 1})
        self.assertEqual(set(report.recomputed), {"B1", "C1", "D1", "F1"})
        self.assertEqual(len(report.recomputed), len(set(report.recomputed)))

    def test_formula_rewire_updates_graph(self):
        s = Sheet()
        s.set_many({"A1": 1, "B1": 10, "C1": "=A1+1"})
        self.assertEqual(s.get("C1"), 2)
        s.set("C1", "=B1+1")  # C1 now reads B1, not A1
        self.assertEqual(s.get("C1"), 11)
        report = s.set("A1", 99)
        self.assertEqual(report.recomputed, [])  # A1 no longer feeds C1
        report = s.set("B1", 20)
        self.assertEqual(report.recomputed, ["C1"])
        self.assertEqual(s.get("C1"), 21)

    def test_value_to_formula_and_back(self):
        s = Sheet()
        s.set_many({"A1": 3, "A2": "=A1*2"})
        s.set("A1", "=5+5")
        self.assertEqual(s.get("A2"), 20)
        s.set("A1", 1)
        self.assertEqual(s.get("A2"), 2)

    def test_range_dependency_propagates(self):
        s = Sheet()
        s.set_many({"A1": 1, "A2": 2, "A3": 3, "B1": "=SUM(A1:A3)"})
        report = s.set("A2", 20)
        self.assertEqual(report.recomputed, ["B1"])
        self.assertEqual(s.get("B1"), 24)

    def test_error_then_fix_propagates(self):
        s = Sheet()
        s.set_many({"A1": 0, "A2": "=10/A1", "A3": "=A2+1"})
        self.assertEqual(s.get("A3").code, "#DIV/0!")
        report = s.set("A1", 2)
        self.assertEqual(set(report.recomputed), {"A2", "A3"})
        self.assertEqual(s.get("A3"), 6)
        self.assertEqual(s.errors(), {})


class TestIncrementalEqualsFull(unittest.TestCase):
    def _assert_same_as_full(self, sheet):
        before = sheet.to_dict()
        sheet.evaluate_all()
        after = sheet.to_dict()
        self.assertEqual(set(before), set(after))
        for addr in before:
            a, b = before[addr], after[addr]
            if isinstance(a, CellError):
                self.assertIsInstance(b, CellError, addr)
                self.assertEqual(a.code, b.code, addr)
            else:
                self.assertEqual(a, b, addr)

    def test_chain_after_edits(self):
        s = build_chain(20)
        s.set("A1", 42)
        s.set("A10", "=A9*2")
        s.set("A3", 0)
        self._assert_same_as_full(s)

    def test_diamond_after_edits(self):
        s = build_diamond()
        s.set("A1", -5)
        s.set("D1", "=B1*C1")
        self._assert_same_as_full(s)

    def test_after_cycle_created_and_broken(self):
        s = Sheet()
        s.set_many({"A1": "=B1+1", "B1": 1, "C1": "=A1*2"})
        s.set("B1", "=A1+1")  # creates cycle
        self._assert_same_as_full(s)
        s.set("B1", 5)        # breaks it
        self._assert_same_as_full(s)
        self.assertEqual(s.get("C1"), 12)

    def test_full_recompute_count(self):
        s = build_chain(10)
        report = s.evaluate_all()
        self.assertEqual(report.recomputed_count, 9)

    def test_incremental_is_strictly_less_work(self):
        s = build_chain(100)
        full = s.evaluate_all().recomputed_count
        inc = s.set("A99", 0).recomputed_count
        self.assertEqual(full, 99)
        self.assertEqual(inc, 1)  # only A100 downstream of A99
        self.assertLess(inc, full)


class TestLongChainPerformanceShape(unittest.TestCase):
    def test_ten_thousand_chain(self):
        s = build_chain(10_000)
        self.assertEqual(s.get("A10000"), 10_000)
        report = s.set("A1", 2)
        self.assertEqual(report.recomputed_count, 9_999)
        self.assertEqual(s.get("A10000"), 10_001)
        report = s.set("A9999", 0)
        self.assertEqual(report.recomputed, ["A10000"])


if __name__ == "__main__":
    unittest.main()
