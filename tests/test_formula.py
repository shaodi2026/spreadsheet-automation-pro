"""v2 formula engine tests: parsing, evaluation, errors, cycles."""
import unittest

from spreadsheet_automation_pro.formula import (
    Sheet, CellError, FormulaParseError, CircularReferenceError,
    parse_formula, formula_references, evaluate_formula,
    parse_address, format_address, col_to_index, index_to_col, expand_range,
)


class TestAddresses(unittest.TestCase):
    def test_col_index_roundtrip(self):
        for col in ["A", "Z", "AA", "AZ", "BA", "XFD"]:
            self.assertEqual(index_to_col(col_to_index(col)), col)

    def test_parse_address(self):
        self.assertEqual(parse_address("B12"), (2, 12))
        self.assertEqual(parse_address("$c$3"), (3, 3))
        self.assertEqual(format_address(27, 5), "AA5")

    def test_bad_address(self):
        for bad in ["", "1A", "A0", "A", "12", "A-1"]:
            with self.assertRaises(ValueError):
                parse_address(bad)

    def test_expand_range(self):
        self.assertEqual(expand_range("A1", "B2"), ["A1", "B1", "A2", "B2"])
        self.assertEqual(expand_range("B2", "A1"), ["A1", "B1", "A2", "B2"])
        self.assertEqual(expand_range("A1", "A3"), ["A1", "A2", "A3"])


class TestParsing(unittest.TestCase):
    def test_references_simple(self):
        self.assertEqual(formula_references(parse_formula("=A1+B2")), {"A1", "B2"})

    def test_references_range_expanded(self):
        refs = formula_references(parse_formula("=SUM(A1:A3)+B1"))
        self.assertEqual(refs, {"A1", "A2", "A3", "B1"})

    def test_references_absolute(self):
        self.assertEqual(formula_references(parse_formula("=$A$1+B$2")), {"A1", "B2"})

    def test_parse_without_equals(self):
        self.assertEqual(evaluate_formula("1+2"), 3)

    def test_parse_errors(self):
        for bad in ["=", "=A1+", "=(A1", "=FOO(1)", "=A1 B2", "=1++", "=SUM(A1:)"]:
            with self.assertRaises(FormulaParseError, msg=bad):
                parse_formula(bad)

    def test_range_too_large(self):
        with self.assertRaises(FormulaParseError):
            formula_references(parse_formula("=SUM(A1:ZZ10000)"))


class TestEvaluation(unittest.TestCase):
    def test_arithmetic_precedence(self):
        self.assertEqual(evaluate_formula("=2+3*4"), 14)
        self.assertEqual(evaluate_formula("=(2+3)*4"), 20)
        self.assertEqual(evaluate_formula("=2^3^2"), 512)  # right-assoc
        self.assertEqual(evaluate_formula("=-3+5"), 2)
        self.assertEqual(evaluate_formula("=10%3"), 1)
        self.assertEqual(evaluate_formula("=7/2"), 3.5)

    def test_cell_refs(self):
        self.assertEqual(evaluate_formula("=A1+B2", {"A1": 3, "B2": 4}), 7)
        self.assertEqual(evaluate_formula("=A1*A1", {"A1": 5}), 25)

    def test_numeric_string_coercion(self):
        self.assertEqual(evaluate_formula("=A1+1", {"A1": "41"}), 42)

    def test_text_arithmetic_is_value_error(self):
        result = evaluate_formula("=A1+1", {"A1": "hello"})
        self.assertIsInstance(result, CellError)
        self.assertEqual(result.code, "#VALUE!")

    def test_division_by_zero(self):
        for formula in ["=1/0", "=1%0", "=MOD(1,0)"]:
            result = evaluate_formula(formula)
            self.assertIsInstance(result, CellError)
            self.assertEqual(result.code, "#DIV/0!", formula)

    def test_missing_reference(self):
        result = evaluate_formula("=Z9+1")
        self.assertIsInstance(result, CellError)
        self.assertEqual(result.code, "#REF!")

    def test_comparisons(self):
        self.assertIs(evaluate_formula("=3>2"), True)
        self.assertIs(evaluate_formula("=3<=3"), True)
        self.assertIs(evaluate_formula("=3<>3"), False)
        self.assertIs(evaluate_formula('="abc"="ABC"'), True)  # case-insensitive text

    def test_aggregates_over_range(self):
        values = {"A1": 1, "A2": 2, "A3": 3, "A4": "x"}  # A5 unset: skipped
        self.assertEqual(evaluate_formula("=SUM(A1:A5)", values), 6)
        self.assertEqual(evaluate_formula("=AVERAGE(A1:A3)", values), 2.0)
        self.assertEqual(evaluate_formula("=MIN(A1:A3)", values), 1)
        self.assertEqual(evaluate_formula("=MAX(A1:A3)", values), 3)
        self.assertEqual(evaluate_formula("=COUNT(A1:A5)", values), 3)
        self.assertEqual(evaluate_formula("=COUNTA(A1:A5)", values), 4)

    def test_average_empty_is_div0(self):
        result = evaluate_formula("=AVERAGE(A1:A3)")
        self.assertEqual(result.code, "#DIV/0!")

    def test_scalar_functions(self):
        self.assertEqual(evaluate_formula("=ABS(-7)"), 7)
        self.assertEqual(evaluate_formula("=SQRT(9)"), 3.0)
        self.assertEqual(evaluate_formula("=SQRT(-1)").code, "#NUM!")
        self.assertEqual(evaluate_formula("=ROUND(2.5)"), 3.0)  # half-up
        self.assertEqual(evaluate_formula("=ROUND(1.234,2)"), 1.23)
        self.assertEqual(evaluate_formula("=POWER(2,10)"), 1024)
        self.assertEqual(evaluate_formula("=MOD(17,5)"), 2)

    def test_if_is_lazy(self):
        # The untaken branch divides by zero; lazy IF must not evaluate it.
        self.assertEqual(evaluate_formula("=IF(TRUE,1,1/0)"), 1)
        self.assertEqual(evaluate_formula("=IF(FALSE,1/0,2)"), 2)
        self.assertIs(evaluate_formula("=IF(FALSE,1)"), False)

    def test_logic_functions(self):
        self.assertIs(evaluate_formula("=AND(TRUE,1=1)"), True)
        self.assertIs(evaluate_formula("=OR(FALSE,2>3)"), False)
        self.assertIs(evaluate_formula("=NOT(FALSE)"), True)

    def test_nested_formula(self):
        values = {"A1": 10, "A2": 20, "B1": 5}
        self.assertEqual(evaluate_formula("=SUM(A1:A2)*B1+1", values), 151)


class TestSheetBasics(unittest.TestCase):
    def test_set_get_formula(self):
        s = Sheet()
        s.set("A1", 10)
        s.set("A2", "=A1*2")
        self.assertEqual(s.get("A2"), 20)
        self.assertTrue(s.is_formula("A2"))
        self.assertEqual(s.dependencies("A2"), {"A1"})
        self.assertEqual(s.dependents("A1"), {"A2"})

    def test_topological_chain(self):
        s = Sheet()
        s.set("A1", 1)
        s.set("A3", "=A2+1")  # forward reference, A2 not set yet
        self.assertEqual(s.get("A3").code, "#REF!")
        s.set("A2", "=A1+1")
        self.assertEqual(s.get("A2"), 2)
        self.assertEqual(s.get("A3"), 3)

    def test_error_propagates_to_dependents(self):
        s = Sheet()
        s.set("A1", "=1/0")
        s.set("A2", "=A1+1")
        self.assertEqual(s.get("A1").code, "#DIV/0!")
        self.assertEqual(s.get("A2").code, "#DIV/0!")

    def test_empty_as_zero_mode(self):
        s = Sheet(empty_as_zero=True)
        s.set("A1", "=B1+5")
        self.assertEqual(s.get("A1"), 5)

    def test_from_grid_and_to_grid(self):
        s = Sheet.from_grid([[1, 2], ["=A1+B1", "=SUM(A1:B1)+A2"]])
        self.assertEqual(s.get("A2"), 3)
        self.assertEqual(s.get("B2"), 6)
        grid = s.to_grid()
        self.assertEqual(grid[1][0], 3)

    def test_from_grid_numeric_strings(self):
        s = Sheet.from_grid([["10", "=A1*3"]])
        self.assertEqual(s.get("B1"), 30)

    def test_bad_formula_rejected_at_set(self):
        s = Sheet()
        with self.assertRaises(FormulaParseError):
            s.set("A1", "=A1+")
        self.assertNotIn("A1", s)

    def test_clear_cell_breaks_dependents(self):
        s = Sheet()
        s.set("A1", 5)
        s.set("A2", "=A1+1")
        s.clear("A1")
        self.assertEqual(s.get("A2").code, "#REF!")

    def test_errors_dict(self):
        s = Sheet()
        s.set("A1", "=1/0")
        s.set("A2", 3)
        errs = s.errors()
        self.assertEqual(set(errs), {"A1"})
        self.assertEqual(errs["A1"].code, "#DIV/0!")

    def test_item_access(self):
        s = Sheet()
        s["A1"] = 2
        s["A2"] = "=A1^3"
        self.assertEqual(s["A2"], 8)


class TestCycles(unittest.TestCase):
    def test_two_cell_cycle_path(self):
        s = Sheet()
        s.set("A1", "=B2+1")
        s.set("B2", "=A1+1")
        cycles = s.detect_cycles()
        self.assertEqual(len(cycles), 1)
        path = cycles[0]
        self.assertEqual(path[0], path[-1])
        self.assertEqual(set(path[:-1]), {"A1", "B2"})
        self.assertEqual(s.get("A1").code, "#CYCLE!")
        self.assertEqual(s.get("B2").code, "#CYCLE!")

    def test_self_reference_cycle(self):
        s = Sheet()
        s.set("A1", "=A1+1")
        self.assertEqual(s.detect_cycles(), [["A1", "A1"]])
        self.assertEqual(s.get("A1").code, "#CYCLE!")

    def test_three_cell_cycle_path_is_real(self):
        s = Sheet()
        s.set("A1", "=B1+1")
        s.set("B1", "=C1+1")
        s.set("C1", "=A1+1")
        (path,) = s.detect_cycles()
        self.assertEqual(len(path), 4)
        for a, b in zip(path, path[1:]):
            self.assertIn(b, s.dependencies(a), f"{a} should read {b}")

    def test_cycle_error_carries_path(self):
        s = Sheet()
        s.set("A1", "=B1")
        s.set("B1", "=A1")
        err = s.get("A1")
        self.assertEqual(err.code, "#CYCLE!")
        self.assertEqual(err.path[0], err.path[-1])
        self.assertIn("->", str(err))

    def test_dependent_of_cycle_gets_cycle_error(self):
        s = Sheet()
        s.set("A1", "=B1+1")
        s.set("B1", "=A1+1")
        s.set("C1", "=A1*10")
        self.assertEqual(s.get("C1").code, "#CYCLE!")

    def test_breaking_cycle_restores_values(self):
        s = Sheet()
        s.set("A1", "=B1+1")
        s.set("B1", "=A1+1")
        s.set("B1", 10)
        self.assertEqual(s.detect_cycles(), [])
        self.assertEqual(s.get("A1"), 11)

    def test_check_cycles_raises(self):
        s = Sheet()
        s.set("A1", "=A1")
        with self.assertRaises(CircularReferenceError) as ctx:
            s.check_cycles()
        self.assertEqual(ctx.exception.path, ["A1", "A1"])

    def test_acyclic_sheet_has_no_cycles(self):
        s = Sheet()
        s.set("A1", 1)
        s.set("A2", "=A1+1")
        s.set("A3", "=SUM(A1:A2)")
        self.assertEqual(s.detect_cycles(), [])
        self.assertTrue(s.check_cycles())

    def test_cycle_through_range(self):
        s = Sheet()
        s.set("A1", 1)
        s.set("A2", "=SUM(A1:A2)")  # range includes itself
        self.assertEqual(s.get("A2").code, "#CYCLE!")


if __name__ == "__main__":
    unittest.main()
