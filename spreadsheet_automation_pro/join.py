"""Multi-table joins: inner / left / right / full, multi-key, guarded.

This module complements :func:`spreadsheet_automation_pro.merge.merge_tables`
(the v1 key-aligned merge, kept unchanged for compatibility) with a full
relational join:

* four join types: ``inner``, ``left``, ``right``, ``full`` (``outer`` is
  accepted as an alias for ``full``);
* single- or multi-column keys, with different key names per side
  (``left_on`` / ``right_on``);
* configurable key normalization (strip whitespace, case-folding,
  whitespace collapsing, numeric comparison);
* Cartesian-explosion protection: if duplicated keys would expand beyond
  a configured threshold, :class:`JoinExplosionError` is raised *before*
  any output rows are materialized;
* column-conflict suffix strategy: same-named non-key columns from both
  sides are renamed with configurable suffixes (default ``_x`` / ``_y``),
  or rejected when ``suffixes=None``.

Tables use the package-wide ``(headers, rows)`` convention, where rows are
dicts. Output order is deterministic: left rows in order (each followed
by its matches in right-table order), then right-only rows in right-table
order for ``right`` / ``full`` joins.
"""
from __future__ import annotations

__all__ = [
    "JoinError",
    "JoinExplosionError",
    "join_tables",
    "join_rows",
    "join_many",
    "normalize_key_value",
]

JOIN_TYPES = ("inner", "left", "right", "full")

DEFAULT_MAX_GROUP_PRODUCT = 100_000
DEFAULT_MAX_OUTPUT_ROWS = 5_000_000


class JoinError(ValueError):
    """Raised for invalid join requests (bad keys, column conflicts)."""


class JoinExplosionError(JoinError):
    """Raised when duplicated keys would explode the output size.

    Carries ``key`` (the offending normalized key, when a single group is
    to blame), ``left_count``, ``right_count`` and ``limit`` so callers can
    report exactly which key blew up.
    """

    def __init__(self, message, key=None, left_count=None, right_count=None, limit=None):
        super().__init__(message)
        self.key = key
        self.left_count = left_count
        self.right_count = right_count
        self.limit = limit


# ---------------------------------------------------------------------------
# Key normalization
# ---------------------------------------------------------------------------

def _normalization_options(normalize):
    opts = {"strip": True, "casefold": False, "collapse_space": False, "numeric": False}
    if normalize is None:
        return opts
    if isinstance(normalize, bool):
        opts["strip"] = normalize
        return opts
    if isinstance(normalize, dict):
        unknown = set(normalize) - set(opts)
        if unknown:
            raise JoinError(f"unknown normalization options: {sorted(unknown)}")
        opts.update(normalize)
        return opts
    raise JoinError("normalize must be None, a bool, or a dict of options")


def normalize_key_value(value, normalize=None):
    """Normalize one key component for comparison.

    ``None`` is the SQL-style null: it never matches anything, not even
    another ``None``. Everything else is compared as a normalized string
    (so ``1`` matches ``"1"`` from CSV input) unless ``numeric`` is on, in
    which case numeric-looking values compare by numeric value
    (``"01"`` matches ``1``).
    """
    opts = _normalization_options(normalize)
    return _normalize_with_opts(value, opts)


def _normalize_with_opts(value, opts):
    if value is None:
        return None
    if opts["numeric"]:
        try:
            return ("num", float(str(value).strip()))
        except (TypeError, ValueError):
            pass
    s = str(value)
    if opts["strip"]:
        s = s.strip()
    if opts["collapse_space"]:
        s = " ".join(s.split())
    if opts["casefold"]:
        s = s.casefold()
    return ("str", s)


def _row_key(row, key_cols, opts):
    parts = []
    for col in key_cols:
        part = _normalize_with_opts(row.get(col, ""), opts)
        if part is None:
            return None  # null key: never matches
        parts.append(part)
    return tuple(parts)


# ---------------------------------------------------------------------------
# Join
# ---------------------------------------------------------------------------

def _resolve_keys(on, left_on, right_on):
    if on is not None and (left_on is not None or right_on is not None):
        raise JoinError("pass either 'on' or 'left_on'/'right_on', not both")
    if on is not None:
        left_keys = [on] if isinstance(on, str) else list(on)
        right_keys = list(left_keys)
    else:
        if left_on is None or right_on is None:
            raise JoinError("join keys required: pass 'on' or both 'left_on' and 'right_on'")
        left_keys = [left_on] if isinstance(left_on, str) else list(left_on)
        right_keys = [right_on] if isinstance(right_on, str) else list(right_on)
    if not left_keys or len(left_keys) != len(right_keys):
        raise JoinError("left and right key lists must be non-empty and equally long")
    return left_keys, right_keys


def _output_columns(left_headers, right_headers, left_keys, right_keys, suffixes):
    """Compute output headers plus (output_col, side, source_col) mappings."""
    right_key_set = set(right_keys)
    left_key_set = set(left_keys)
    left_nonkey = [h for h in left_headers if h not in left_key_set]
    right_nonkey = [h for h in right_headers if h not in right_key_set]
    conflicts = [h for h in left_nonkey if h in set(right_nonkey)]
    if conflicts and suffixes is None:
        raise JoinError(
            f"column conflicts {conflicts}: pass suffixes to disambiguate"
        )
    left_suffix, right_suffix = suffixes if suffixes else ("", "")

    used = set(left_keys)
    names = {}  # (side, source_col) -> output_col

    def claim(candidate):
        name = candidate
        n = 2
        while name in used:
            name = f"{candidate}_{n}"
            n += 1
        used.add(name)
        return name

    # Non-conflicting columns keep their original names first, so a column
    # literally named e.g. "v_x" is never displaced by a suffixed "v".
    for side, cols in (("left", left_nonkey), ("right", right_nonkey)):
        for col in cols:
            if col not in conflicts:
                names[(side, col)] = claim(col)
    for side, cols, suffix in (
        ("left", left_nonkey, left_suffix),
        ("right", right_nonkey, right_suffix),
    ):
        for col in cols:
            if col in conflicts:
                names[(side, col)] = claim(col + suffix)

    mapping = (
        [(names[("left", col)], "left", col) for col in left_nonkey]
        + [(names[("right", col)], "right", col) for col in right_nonkey]
    )
    headers = list(left_keys) + [m[0] for m in mapping]
    return headers, mapping


def join_tables(left, right, on=None, how="inner", left_on=None, right_on=None,
                suffixes=("_x", "_y"), normalize=None, fill_value="",
                max_group_product=DEFAULT_MAX_GROUP_PRODUCT,
                max_output_rows=DEFAULT_MAX_OUTPUT_ROWS,
                return_stats=False):
    """Join two ``(headers, rows)`` tables.

    Parameters
    ----------
    on : str or list of str
        Key column(s) present under the same name in both tables.
    left_on, right_on : str or list of str
        Key columns when the names differ between sides.
    how : 'inner' | 'left' | 'right' | 'full' ('outer' aliases 'full')
    suffixes : (str, str) or None
        Suffixes for same-named non-key columns from the left/right side.
        ``None`` raises JoinError on any conflict.
    normalize : dict or bool or None
        Key normalization options: ``strip`` (default True), ``casefold``,
        ``collapse_space``, ``numeric``.
    fill_value :
        Value used for the missing side of unmatched rows.
    max_group_product : int or None
        Maximum allowed ``left_count * right_count`` for one key group.
        Exceeding it raises JoinExplosionError before materializing rows.
    max_output_rows : int or None
        Maximum allowed total output rows (estimated up front).
    return_stats : bool
        When True, return ``(headers, rows, stats)``.

    Returns ``(headers, rows)`` (plus stats when requested). Key columns
    appear once, under the left key names; unmatched right-side rows take
    their key values from the right table.
    """
    if how == "outer":
        how = "full"
    if how not in JOIN_TYPES:
        raise JoinError(f"bad join type {how!r} (expected one of {JOIN_TYPES})")
    left_headers, left_rows = left
    right_headers, right_rows = right
    left_keys, right_keys = _resolve_keys(on, left_on, right_on)
    for col in left_keys:
        if col not in left_headers:
            raise JoinError(f"left key column {col!r} not in left headers {left_headers}")
    for col in right_keys:
        if col not in right_headers:
            raise JoinError(f"right key column {col!r} not in right headers {right_headers}")

    opts = _normalization_options(normalize)
    headers, mapping = _output_columns(
        left_headers, right_headers, left_keys, right_keys, suffixes
    )

    # Index the right side by normalized key.
    right_index = {}
    right_keys_by_row = []
    for idx, row in enumerate(right_rows):
        key = _row_key(row, right_keys, opts)
        right_keys_by_row.append(key)
        if key is not None:
            right_index.setdefault(key, []).append(idx)

    left_keys_by_row = [_row_key(row, left_keys, opts) for row in left_rows]
    left_group_counts = {}
    for key in left_keys_by_row:
        if key is not None:
            left_group_counts[key] = left_group_counts.get(key, 0) + 1

    # Explosion guard: estimate output size before building any rows.
    estimated = 0
    max_product = 0
    matched_right = set()
    for key, lcount in left_group_counts.items():
        rcount = len(right_index.get(key, ()))
        product = lcount * rcount
        max_product = max(max_product, product)
        if max_group_product is not None and product > max_group_product:
            display_key = tuple(part[1] for part in key)
            raise JoinExplosionError(
                f"key {display_key!r} would expand to {product} rows "
                f"({lcount} left x {rcount} right), limit is {max_group_product}",
                key=display_key, left_count=lcount, right_count=rcount,
                limit=max_group_product,
            )
        estimated += product
    if how in ("left", "full"):
        estimated += sum(1 for k in left_keys_by_row if k is None or k not in right_index)
    if how in ("right", "full"):
        matched = {
            idx
            for key in left_group_counts
            for idx in right_index.get(key, ())
        }
        estimated += len(right_rows) - len(matched)
    if max_output_rows is not None and estimated > max_output_rows:
        raise JoinExplosionError(
            f"join would produce about {estimated} rows, limit is {max_output_rows}",
            limit=max_output_rows,
        )

    def build_row(left_row, right_row):
        out = {}
        for lk, rk in zip(left_keys, right_keys):
            if left_row is not None:
                out[lk] = left_row.get(lk, "")
            else:
                out[lk] = right_row.get(rk, "")
        for out_col, side, src in mapping:
            src_row = left_row if side == "left" else right_row
            out[out_col] = src_row.get(src, "") if src_row is not None else fill_value
        return out

    out_rows = []
    matched_pairs = 0
    left_only = 0
    for i, lrow in enumerate(left_rows):
        key = left_keys_by_row[i]
        matches = right_index.get(key, ()) if key is not None else ()
        if matches:
            for j in matches:
                matched_right.add(j)
                matched_pairs += 1
                out_rows.append(build_row(lrow, right_rows[j]))
        elif how in ("left", "full"):
            left_only += 1
            out_rows.append(build_row(lrow, None))
        else:
            left_only += 1

    right_only = 0
    if how in ("right", "full"):
        for j, rrow in enumerate(right_rows):
            if j not in matched_right:
                right_only += 1
                out_rows.append(build_row(None, rrow))
    else:
        right_only = len(right_rows) - len(matched_right)

    if return_stats:
        stats = {
            "how": how,
            "left_rows": len(left_rows),
            "right_rows": len(right_rows),
            "matched_pairs": matched_pairs,
            "left_only": left_only,
            "right_only": right_only,
            "output_rows": len(out_rows),
            "max_group_product": max_product,
            "estimated_rows": estimated,
        }
        return headers, out_rows, stats
    return headers, out_rows


def join_rows(left_rows, right_rows, **kwargs):
    """Join two lists of dicts, inferring headers from row keys."""
    def infer(rows):
        headers = []
        for row in rows:
            for key in row:
                if key not in headers:
                    headers.append(key)
        return headers

    return join_tables(
        (infer(left_rows), list(left_rows)),
        (infer(right_rows), list(right_rows)),
        **kwargs,
    )


def join_many(tables, on=None, how="inner", **kwargs):
    """Join three or more tables left-to-right on shared key(s).

    Each step applies :func:`join_tables` with the same options, so
    normalization and explosion guards apply at every step.
    """
    tables = list(tables)
    if not tables:
        raise JoinError("join_many needs at least one table")
    result = tables[0]
    for nxt in tables[1:]:
        result = join_tables(result, nxt, on=on, how=how, **kwargs)
    return result
