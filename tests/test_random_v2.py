"""Randomized oracle tests for v2 features.

Each test compares the implementation against an independent naive
reference (Python ``eval`` on generated expressions, a nested-loop join,
a fresh full recalculation, and a naive DFS cycle check) over many seeded
random cases.
"""
import random
import unittest

from spreadsheet_automation_pro.formula import Sheet, CellError, evaluate_formula
from spreadsheet_automation_pro.join import join_tables


# ---------------------------------------------------------------------------
# Formula evaluation vs Python eval
# ---------------------------------------------------------------------------

def _gen_expr(rng, cells, depth=0):
    """Generate (formula_text, python_text) for a random arithmetic expr.

    Both texts denote the same computation; the Python text replaces cell
    references with ``V['A1']`` lookups so it can be eval'd directly.
    Division/modulo denominators are wrapped to avoid zero.
    """
    if depth >= 3 or rng.random() < 0.35:
        if cells and rng.random() < 0.6:
            cell = rng.choice(cells)
            return cell, f"V[{cell!r}]"
        n = rng.randint(1, 20)
        return str(n), str(n)
    kind = rng.random()
    if kind < 0.15:
        f1, p1 = _gen_expr(rng, cells, depth + 1)
        f2, p2 = _gen_expr(rng, cells, depth + 1)
        return f"({f1}+{f2})", f"({p1}+{p2})"
    if kind < 0.30:
        f1, p1 = _gen_expr(rng, cells, depth + 1)
        f2, p2 = _gen_expr(rng, cells, depth + 1)
        return f"({f1}-{f2})", f"({p1}-{p2})"
    if kind < 0.45:
        f1, p1 = _gen_expr(rng, cells, depth + 1)
        f2, p2 = _gen_expr(rng, cells, depth + 1)
        return f"({f1}*{f2})", f"({p1}*{p2})"
    if kind < 0.60:
        f1, p1 = _gen_expr(rng, cells, depth + 1)
        f2, p2 = _gen_expr(rng, cells, depth + 1)
        # denominator: abs(x)+1 is never zero
        return f"({f1}/(ABS({f2})+1))", f"({p1}/(abs({p2})+1))"
    if kind < 0.70:
        f1, p1 = _gen_expr(rng, cells, depth + 1)
        return f"(-{f1})", f"(-{p1})"
    if kind < 0.80:
        f1, p1 = _gen_expr(rng, cells, depth + 1)
        e = rng.randint(0, 3)
        return f"({f1}^{e})", f"({p1}**{e})"
    if kind < 0.90:
        f1, p1 = _gen_expr(rng, cells, depth + 1)
        f2, p2 = _gen_expr(rng, cells, depth + 1)
        return f"SUM({f1},{f2})", f"({p1}+{p2})"
    f1, p1 = _gen_expr(rng, cells, depth + 1)
    f2, p2 = _gen_expr(rng, cells, depth + 1)
    return f"MAX({f1},{f2})", f"max({p1},{p2})"


class TestFormulaVsEval(unittest.TestCase):
    def test_random_expressions_match_eval(self):
        rng = random.Random(20261210)
        cells = ["A1", "A2", "B1", "B2", "C1"]
        for trial in range(300):
            values = {c: rng.randint(-10, 10) for c in cells}
            formula, py = _gen_expr(rng, cells)
            expected = eval(py, {"__builtins__": {}}, {"V": values, "abs": abs, "max": max})
            got = evaluate_formula("=" + formula, values)
            self.assertNotIsInstance(got, CellError, f"{formula} -> {got}")
            self.assertAlmostEqual(float(got), float(expected), places=9,
                                   msg=f"trial {trial}: {formula} with {values}")

    def test_random_sheets_match_eval(self):
        rng = random.Random(777)
        for trial in range(50):
            sheet = Sheet()
            values = {}
            base = [f"A{i}" for i in range(1, 6)]
            for c in base:
                values[c] = rng.randint(1, 9)
                sheet.set(c, values[c])
            formula, py = _gen_expr(rng, base)
            sheet.set("Z1", "=" + formula)
            expected = eval(py, {"__builtins__": {}}, {"V": values, "abs": abs, "max": max})
            self.assertAlmostEqual(float(sheet.get("Z1")), float(expected), places=9)


# ---------------------------------------------------------------------------
# Join vs naive nested loop
# ---------------------------------------------------------------------------

def _naive_join(left, right, on, how, normalize=None):
    """Reference join: plain nested loops, same documented semantics."""
    lh, lrows = left
    rh, rrows = right
    keys = [on] if isinstance(on, str) else list(on)
    opts = {"strip": True, "casefold": False}
    if normalize:
        opts.update(normalize)

    def norm(v):
        if v is None:
            return None
        s = str(v)
        if opts["strip"]:
            s = s.strip()
        if opts["casefold"]:
            s = s.casefold()
        return s

    def key_of(row):
        parts = tuple(norm(row.get(k, "")) for k in keys)
        return None if any(p is None for p in parts) else parts

    left_nonkey = [h for h in lh if h not in keys]
    right_nonkey = [h for h in rh if h not in keys]
    conflicts = set(left_nonkey) & set(right_nonkey)

    def build(lrow, rrow):
        out = {}
        for k in keys:
            out[k] = lrow.get(k, "") if lrow is not None else rrow.get(k, "")
        for c in left_nonkey:
            out[c + "_x" if c in conflicts else c] = lrow.get(c, "") if lrow else ""
        for c in right_nonkey:
            out[c + "_y" if c in conflicts else c] = rrow.get(c, "") if rrow else ""
        return out

    out = []
    matched_right = set()
    for lrow in lrows:
        lk = key_of(lrow)
        hits = [j for j, rrow in enumerate(rrows)
                if lk is not None and key_of(rrow) == lk]
        if hits:
            for j in hits:
                matched_right.add(j)
                out.append(build(lrow, rrows[j]))
        elif how in ("left", "full"):
            out.append(build(lrow, None))
    if how in ("right", "full"):
        for j, rrow in enumerate(rrows):
            if j not in matched_right:
                out.append(build(None, rrow))
    return out


class TestJoinVsNaive(unittest.TestCase):
    def test_random_joins_match_naive(self):
        rng = random.Random(4242)
        key_pool = ["1", "2", "3", " 2 ", "4", "A", "a", None, "5"]
        for trial in range(200):
            def make(side):
                rows = []
                for i in range(rng.randint(0, 8)):
                    rows.append({
                        "id": rng.choice(key_pool),
                        "v": f"{side}{i}",
                        "shared": f"s{i}",
                    })
                return (["id", "v", "shared"], rows)

            left, right = make("L"), make("R")
            # right side uses a different non-key name half the time
            if rng.random() < 0.5:
                right = (["id", "w", "shared"],
                         [{"id": r["id"], "w": r["v"], "shared": r["shared"]}
                          for r in right[1]])
            how = rng.choice(["inner", "left", "right", "full"])
            normalize = {"casefold": True} if rng.random() < 0.3 else None
            headers, rows = join_tables(left, right, on="id", how=how, normalize=normalize)
            expected = _naive_join(left, right, "id", how, normalize)
            self.assertEqual(rows, expected,
                             f"trial {trial} how={how} normalize={normalize}")

    def test_random_multikey_joins_match_naive(self):
        rng = random.Random(99)
        for trial in range(100):
            def make(side):
                rows = []
                for i in range(rng.randint(0, 7)):
                    rows.append({
                        "a": rng.choice(["x", "y", "z"]),
                        "b": rng.choice(["1", "2"]),
                        "v": f"{side}{i}",
                    })
                return (["a", "b", "v"], rows)

            left, right = make("L"), make("R")
            how = rng.choice(["inner", "left", "right", "full"])
            _, rows = join_tables(left, right, on=["a", "b"], how=how)
            # naive reference with composite key via tuple-valued rows
            def as_single(table):
                h, rs = table
                return (["k", "v"],
                        [{"k": f"{r['a']}|{r['b']}", "v": r["v"]} for r in rs])

            expected_single = _naive_join(as_single(left), as_single(right), "k", how)
            got_single = [
                {"k": f"{r['a']}|{r['b']}", "v_x": r.get("v_x", r.get("v")),
                 "v_y": r.get("v_y", "")}
                for r in rows
            ]
            # compare as multisets of (key, left-v, right-v)
            exp_t = sorted((r["k"], r["v_x"], r["v_y"]) for r in expected_single)
            got_t = sorted((r["k"], r["v_x"], r["v_y"]) for r in got_single)
            self.assertEqual(got_t, exp_t, f"trial {trial} how={how}")


# ---------------------------------------------------------------------------
# Incremental vs full on random DAGs
# ---------------------------------------------------------------------------

class TestIncrementalVsFullRandom(unittest.TestCase):
    def _random_dag_sheet(self, rng, n=30):
        sheet = Sheet()
        cells = [f"A{i}" for i in range(1, n + 1)]
        raw = {}
        for i, addr in enumerate(cells):
            if i == 0 or rng.random() < 0.3:
                raw[addr] = rng.randint(1, 9)
            else:
                deps = rng.sample(cells[:i], k=min(i, rng.randint(1, 3)))
                raw[addr] = "=" + "+".join(deps)
        sheet.set_many(raw)
        return sheet, cells, raw

    def test_random_edits_match_full(self):
        rng = random.Random(31337)
        for trial in range(40):
            sheet, cells, raw = self._random_dag_sheet(rng)
            for _ in range(15):
                addr = rng.choice(cells)
                idx = cells.index(addr)
                if idx == 0 or rng.random() < 0.5:
                    raw[addr] = rng.randint(-5, 20)
                else:
                    deps = rng.sample(cells[:idx], k=min(idx, rng.randint(1, 2)))
                    raw[addr] = "=" + "*".join(deps) if rng.random() < 0.3 else "=" + "+".join(deps)
                report = sheet.set(addr, raw[addr])
                # recomputed set must be exactly the affected formula cells
                expected_dirty = {a for a in sheet.affected_by(addr)
                                  if sheet.is_formula(a)}
                if sheet.is_formula(addr):
                    expected_dirty.add(addr)
                self.assertEqual(set(report.recomputed), expected_dirty,
                                 f"trial {trial} edit {addr}")
                # values must match a from-scratch full evaluation
                fresh = Sheet()
                fresh.set_many(raw)
                self.assertEqual(sheet.to_dict(), fresh.to_dict(),
                                 f"trial {trial} edit {addr}={raw[addr]}")


# ---------------------------------------------------------------------------
# Cycle detection vs naive DFS
# ---------------------------------------------------------------------------

def _naive_has_cycle(graph):
    """graph: addr -> set of deps. Plain recursive DFS reference."""
    state = {}

    def visit(node):
        state[node] = 1
        for nxt in graph.get(node, ()):
            if state.get(nxt, 0) == 1:
                return True
            if state.get(nxt, 0) == 0 and nxt in graph and visit(nxt):
                return True
        state[node] = 2
        return False

    return any(state.get(n, 0) == 0 and visit(n) for n in list(graph))


class TestCycleDetectionRandom(unittest.TestCase):
    def test_random_graphs_match_naive(self):
        rng = random.Random(2026)
        for trial in range(200):
            n = rng.randint(2, 8)
            cells = [f"A{i}" for i in range(1, n + 1)]
            sheet = Sheet()
            graph = {}
            raw = {}
            for addr in cells:
                deps = {c for c in cells if rng.random() < 0.25}
                if deps:
                    raw[addr] = "=" + "+".join(sorted(deps))
                    graph[addr] = deps
                else:
                    raw[addr] = 1
            sheet.set_many(raw)
            cycles = sheet.detect_cycles()
            self.assertEqual(bool(cycles), _naive_has_cycle(graph),
                             f"trial {trial} graph={graph}")
            for path in cycles:
                self.assertEqual(path[0], path[-1])
                self.assertGreaterEqual(len(path), 2)
                for a, b in zip(path, path[1:]):
                    self.assertIn(b, graph.get(a, set()),
                                  f"path edge {a}->{b} must be a real dependency")
            # every cell on a reported cycle must be in #CYCLE! state
            for path in cycles:
                for addr in path[:-1]:
                    value = sheet.get(addr)
                    self.assertIsInstance(value, CellError)
                    self.assertEqual(value.code, "#CYCLE!")


if __name__ == "__main__":
    unittest.main()
