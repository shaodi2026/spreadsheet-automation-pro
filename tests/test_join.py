"""v2 join tests: four join types, multi-key, normalization, guards."""
import unittest

from spreadsheet_automation_pro.join import (
    join_tables, join_rows, join_many, normalize_key_value,
    JoinError, JoinExplosionError,
)

LEFT = (
    ["id", "name", "amt"],
    [
        {"id": "1", "name": "ann", "amt": "10"},
        {"id": "2", "name": "bob", "amt": "20"},
        {"id": "3", "name": "cid", "amt": "30"},
    ],
)
RIGHT = (
    ["id", "city", "amt"],
    [
        {"id": "2", "city": "hz", "amt": "200"},
        {"id": "3", "city": "sh", "amt": "300"},
        {"id": "4", "city": "bj", "amt": "400"},
    ],
)


class TestJoinTypes(unittest.TestCase):
    def test_inner(self):
        h, rows = join_tables(LEFT, RIGHT, on="id", how="inner")
        self.assertEqual([r["id"] for r in rows], ["2", "3"])
        self.assertEqual(h, ["id", "name", "amt_x", "city", "amt_y"])
        self.assertEqual(rows[0]["amt_x"], "20")
        self.assertEqual(rows[0]["amt_y"], "200")

    def test_left(self):
        h, rows = join_tables(LEFT, RIGHT, on="id", how="left")
        self.assertEqual([r["id"] for r in rows], ["1", "2", "3"])
        self.assertEqual(rows[0]["city"], "")
        self.assertEqual(rows[0]["amt_y"], "")

    def test_right(self):
        h, rows = join_tables(LEFT, RIGHT, on="id", how="right")
        self.assertEqual([r["id"] for r in rows], ["2", "3", "4"])
        self.assertEqual(rows[2]["name"], "")
        self.assertEqual(rows[2]["city"], "bj")

    def test_full(self):
        h, rows = join_tables(LEFT, RIGHT, on="id", how="full")
        self.assertEqual([r["id"] for r in rows], ["1", "2", "3", "4"])
        self.assertEqual(rows[0]["city"], "")
        self.assertEqual(rows[3]["name"], "")

    def test_outer_alias(self):
        _, a = join_tables(LEFT, RIGHT, on="id", how="outer")
        _, b = join_tables(LEFT, RIGHT, on="id", how="full")
        self.assertEqual(a, b)

    def test_bad_how(self):
        with self.assertRaises(JoinError):
            join_tables(LEFT, RIGHT, on="id", how="cross")

    def test_fill_value(self):
        _, rows = join_tables(LEFT, RIGHT, on="id", how="left", fill_value=None)
        self.assertIsNone(rows[0]["city"])

    def test_stats(self):
        _, rows, stats = join_tables(LEFT, RIGHT, on="id", how="full", return_stats=True)
        self.assertEqual(stats["matched_pairs"], 2)
        self.assertEqual(stats["left_only"], 1)
        self.assertEqual(stats["right_only"], 1)
        self.assertEqual(stats["output_rows"], len(rows))


class TestJoinKeys(unittest.TestCase):
    def test_multi_key(self):
        left = (["a", "b", "v"], [
            {"a": "x", "b": "1", "v": "L1"},
            {"a": "x", "b": "2", "v": "L2"},
        ])
        right = (["a", "b", "w"], [
            {"a": "x", "b": "2", "w": "R2"},
            {"a": "x", "b": "1", "w": "R1"},
        ])
        _, rows = join_tables(left, right, on=["a", "b"], how="inner")
        self.assertEqual([(r["v"], r["w"]) for r in rows], [("L1", "R1"), ("L2", "R2")])

    def test_different_key_names(self):
        left = (["order_id", "v"], [{"order_id": "7", "v": "a"}])
        right = (["OID", "w"], [{"OID": "7", "w": "b"}, {"OID": "8", "w": "c"}])
        h, rows = join_tables(left, right, left_on="order_id", right_on="OID", how="full")
        self.assertEqual(h[0], "order_id")
        self.assertEqual(rows[0], {"order_id": "7", "v": "a", "w": "b"})
        self.assertEqual(rows[1], {"order_id": "8", "v": "", "w": "c"})

    def test_missing_key_column(self):
        with self.assertRaises(JoinError):
            join_tables(LEFT, RIGHT, on="nope")

    def test_no_keys_given(self):
        with self.assertRaises(JoinError):
            join_tables(LEFT, RIGHT)

    def test_on_and_left_on_conflict(self):
        with self.assertRaises(JoinError):
            join_tables(LEFT, RIGHT, on="id", left_on="id", right_on="id")

    def test_int_and_string_keys_match(self):
        left = (["id", "v"], [{"id": 1, "v": "a"}])
        right = (["id", "w"], [{"id": "1", "w": "b"}])
        _, rows = join_tables(left, right, on="id")
        self.assertEqual(len(rows), 1)

    def test_none_keys_never_match(self):
        left = (["id", "v"], [{"id": None, "v": "a"}])
        right = (["id", "w"], [{"id": None, "w": "b"}])
        _, rows = join_tables(left, right, on="id", how="inner")
        self.assertEqual(rows, [])
        _, rows = join_tables(left, right, on="id", how="full")
        self.assertEqual(len(rows), 2)


class TestKeyNormalization(unittest.TestCase):
    def test_strip_by_default(self):
        left = (["id", "v"], [{"id": " 1 ", "v": "a"}])
        right = (["id", "w"], [{"id": "1", "w": "b"}])
        _, rows = join_tables(left, right, on="id")
        self.assertEqual(len(rows), 1)

    def test_strip_can_be_disabled(self):
        left = (["id", "v"], [{"id": " 1 ", "v": "a"}])
        right = (["id", "w"], [{"id": "1", "w": "b"}])
        _, rows = join_tables(left, right, on="id", normalize={"strip": False})
        self.assertEqual(rows, [])

    def test_casefold(self):
        left = (["code", "v"], [{"code": "ABC", "v": "a"}])
        right = (["code", "w"], [{"code": "abc", "w": "b"}])
        _, rows = join_tables(left, right, on="code")
        self.assertEqual(rows, [])
        _, rows = join_tables(left, right, on="code", normalize={"casefold": True})
        self.assertEqual(len(rows), 1)

    def test_collapse_space(self):
        left = (["name", "v"], [{"name": "a  b", "v": "1"}])
        right = (["name", "w"], [{"name": "a b", "w": "2"}])
        _, rows = join_tables(left, right, on="name", normalize={"collapse_space": True})
        self.assertEqual(len(rows), 1)

    def test_numeric_keys(self):
        left = (["id", "v"], [{"id": "01", "v": "a"}])
        right = (["id", "w"], [{"id": 1, "w": "b"}])
        _, rows = join_tables(left, right, on="id")
        self.assertEqual(rows, [])
        _, rows = join_tables(left, right, on="id", normalize={"numeric": True})
        self.assertEqual(len(rows), 1)

    def test_normalize_key_value_api(self):
        self.assertIsNone(normalize_key_value(None))
        self.assertEqual(
            normalize_key_value(" A ", {"casefold": True}),
            normalize_key_value("a", {"casefold": True}),
        )

    def test_unknown_normalize_option(self):
        with self.assertRaises(JoinError):
            join_tables(LEFT, RIGHT, on="id", normalize={"bogus": True})


class TestColumnConflicts(unittest.TestCase):
    def test_default_suffixes(self):
        h, _ = join_tables(LEFT, RIGHT, on="id")
        self.assertIn("amt_x", h)
        self.assertIn("amt_y", h)
        self.assertNotIn("amt", h)

    def test_custom_suffixes(self):
        h, rows = join_tables(LEFT, RIGHT, on="id", suffixes=("_left", "_right"))
        self.assertIn("amt_left", h)
        self.assertIn("amt_right", h)

    def test_suffix_none_raises_on_conflict(self):
        with self.assertRaises(JoinError):
            join_tables(LEFT, RIGHT, on="id", suffixes=None)

    def test_suffix_none_ok_without_conflict(self):
        left = (["id", "a"], [{"id": "1", "a": "x"}])
        right = (["id", "b"], [{"id": "1", "b": "y"}])
        h, rows = join_tables(left, right, on="id", suffixes=None)
        self.assertEqual(h, ["id", "a", "b"])

    def test_suffix_collision_gets_numbered(self):
        left = (["id", "v", "v_x"], [{"id": "1", "v": "a", "v_x": "keep"}])
        right = (["id", "v"], [{"id": "1", "v": "b"}])
        h, rows = join_tables(left, right, on="id")
        self.assertEqual(len(h), len(set(h)))  # all headers unique
        self.assertEqual(rows[0]["v_x"], "keep")


class TestExplosionGuard(unittest.TestCase):
    def _dup_tables(self, n_left, n_right):
        left = (["id", "v"], [{"id": "1", "v": str(i)} for i in range(n_left)])
        right = (["id", "w"], [{"id": "1", "w": str(i)} for i in range(n_right)])
        return left, right

    def test_duplicate_keys_expand(self):
        left, right = self._dup_tables(3, 2)
        _, rows = join_tables(left, right, on="id")
        self.assertEqual(len(rows), 6)

    def test_group_product_guard(self):
        left, right = self._dup_tables(10, 10)
        with self.assertRaises(JoinExplosionError) as ctx:
            join_tables(left, right, on="id", max_group_product=50)
        self.assertEqual(ctx.exception.left_count, 10)
        self.assertEqual(ctx.exception.right_count, 10)
        self.assertEqual(ctx.exception.limit, 50)

    def test_output_rows_guard(self):
        left, right = self._dup_tables(10, 10)
        with self.assertRaises(JoinExplosionError):
            join_tables(left, right, on="id", max_group_product=None, max_output_rows=99)

    def test_guard_disabled_with_none(self):
        left, right = self._dup_tables(10, 10)
        _, rows = join_tables(left, right, on="id", max_group_product=None, max_output_rows=None)
        self.assertEqual(len(rows), 100)

    def test_guard_counts_unmatched_for_outer(self):
        left = (["id", "v"], [{"id": str(i), "v": "x"} for i in range(5)])
        right = (["id", "w"], [{"id": str(i), "w": "y"} for i in range(5, 10)])
        with self.assertRaises(JoinExplosionError):
            join_tables(left, right, on="id", how="full", max_output_rows=9)
        _, rows = join_tables(left, right, on="id", how="full", max_output_rows=10)
        self.assertEqual(len(rows), 10)


class TestJoinManyAndRows(unittest.TestCase):
    def test_join_rows_infers_headers(self):
        _, rows = join_rows(
            [{"id": "1", "a": "x"}],
            [{"id": "1", "b": "y"}],
            on="id",
        )
        self.assertEqual(rows, [{"id": "1", "a": "x", "b": "y"}])

    def test_join_many_three_tables(self):
        t1 = (["id", "a"], [{"id": "1", "a": "1"}, {"id": "2", "a": "2"}])
        t2 = (["id", "b"], [{"id": "1", "b": "1"}, {"id": "2", "b": "2"}])
        t3 = (["id", "c"], [{"id": "2", "c": "2"}, {"id": "3", "c": "3"}])
        _, rows = join_many([t1, t2, t3], on="id", how="inner")
        self.assertEqual(rows, [{"id": "2", "a": "2", "b": "2", "c": "2"}])

    def test_join_many_single_table(self):
        h, rows = join_many([LEFT], on="id")
        self.assertEqual(h, LEFT[0])
        self.assertEqual(rows, LEFT[1])

    def test_empty_tables(self):
        empty = (["id", "v"], [])
        _, rows = join_tables(empty, RIGHT, on="id", how="right")
        self.assertEqual(len(rows), 3)
        _, rows = join_tables(empty, RIGHT, on="id", how="inner")
        self.assertEqual(rows, [])

    def test_output_order_deterministic(self):
        left = (["id", "v"], [{"id": "2", "v": "b"}, {"id": "1", "v": "a"}])
        right = (["id", "w"], [{"id": "1", "w": "x"}, {"id": "2", "w": "y"}, {"id": "2", "w": "z"}])
        _, rows = join_tables(left, right, on="id", how="inner")
        self.assertEqual([(r["id"], r["w"]) for r in rows],
                         [("2", "y"), ("2", "z"), ("1", "x")])


if __name__ == "__main__":
    unittest.main()
