"""Formula engine: dependency graph, cycle detection, incremental recalculation.

Supports cell formulas such as ``=A1+B2``, ``=SUM(A1:A5)`` and
``=(A1+B2)*3^2`` with arithmetic, comparisons, parentheses and a small
function library (SUM, AVERAGE/AVG, MIN, MAX, COUNT, COUNTA, ABS, SQRT,
ROUND, POWER, MOD, IF, AND, OR, NOT).

Design notes
------------
* Formulas are parsed once into an AST; references are extracted to build
  a dependency graph (cell -> cells it reads) plus the reverse map
  (cell -> cells that read it).
* Evaluation is topological and iterative, so chains of 10,000+ cells do
  not hit Python's recursion limit.
* Errors are values, not crashes: division by zero yields a ``#DIV/0!``
  :class:`CellError`, a reference to an unset cell yields ``#REF!``, and
  cells on a dependency cycle yield ``#CYCLE!`` carrying the full cycle
  path (e.g. ``A1 -> B2 -> A1``). Errors propagate to dependents.
* Incremental recalculation: :meth:`Sheet.set` recomputes only the edited
  cell and its transitive dependents, in topological order, and reports
  how many cells were recomputed. The result is identical to a full
  recalculation (proven by randomized tests).
"""
from __future__ import annotations

import heapq
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache

__all__ = [
    "CellError",
    "FormulaError",
    "FormulaParseError",
    "CircularReferenceError",
    "RecalcReport",
    "Sheet",
    "parse_address",
    "format_address",
    "col_to_index",
    "index_to_col",
    "expand_range",
    "parse_formula",
    "formula_references",
    "evaluate_formula",
]

MAX_RANGE_CELLS = 200_000


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class FormulaError(Exception):
    """Base class for formula-engine errors."""


class FormulaParseError(FormulaError):
    """Raised when a formula string cannot be parsed."""


class CircularReferenceError(FormulaError):
    """Raised (in strict mode) when a dependency cycle is detected.

    ``path`` is the full cycle, e.g. ``['A1', 'B2', 'A1']``.
    """

    def __init__(self, path):
        self.path = list(path)
        super().__init__("Circular reference: " + " -> ".join(self.path))


@dataclass(frozen=True)
class CellError:
    """An error value stored in a cell instead of raising.

    ``code`` is a spreadsheet-style code (``#DIV/0!``, ``#REF!``,
    ``#VALUE!``, ``#NUM!``, ``#CYCLE!``, ``#NAME?``). ``path`` carries the
    cycle path for ``#CYCLE!`` errors.
    """

    code: str
    message: str = ""
    path: tuple = ()

    def __str__(self):
        if self.path:
            return f"{self.code} ({' -> '.join(self.path)})"
        return self.code

    def __repr__(self):
        return f"CellError({self.code!r})"


class _EvalError(Exception):
    """Internal control-flow exception carrying a CellError."""

    def __init__(self, error: CellError):
        self.error = error
        super().__init__(str(error))


def _div0():
    return _EvalError(CellError("#DIV/0!", "division by zero"))


def _ref(addr):
    return _EvalError(CellError("#REF!", f"reference to unset cell {addr}"))


def _value(msg="value error"):
    return _EvalError(CellError("#VALUE!", msg))


def _num(msg="numeric error"):
    return _EvalError(CellError("#NUM!", msg))


# ---------------------------------------------------------------------------
# Cell addresses
# ---------------------------------------------------------------------------

_ADDR_RE = re.compile(r"^\$?([A-Za-z]+)\$?([0-9]+)$")


def col_to_index(col: str) -> int:
    """'A' -> 1, 'Z' -> 26, 'AA' -> 27."""
    n = 0
    for ch in col.upper():
        if not ("A" <= ch <= "Z"):
            raise ValueError(f"bad column {col!r}")
        n = n * 26 + (ord(ch) - 64)
    return n


def index_to_col(index: int) -> str:
    """1 -> 'A', 27 -> 'AA'."""
    if index < 1:
        raise ValueError("column index must be >= 1")
    letters = []
    while index:
        index, rem = divmod(index - 1, 26)
        letters.append(chr(65 + rem))
    return "".join(reversed(letters))


@lru_cache(maxsize=None)
def parse_address(addr: str):
    """Parse 'B12' (or '$B$12') -> (col_index, row_index), both 1-based."""
    m = _ADDR_RE.match(str(addr).strip())
    if not m:
        raise ValueError(f"bad cell address {addr!r}")
    col = col_to_index(m.group(1))
    row = int(m.group(2))
    if row < 1:
        raise ValueError(f"bad cell address {addr!r}")
    return col, row


def format_address(col: int, row: int) -> str:
    return f"{index_to_col(col)}{row}"


def normalize_address(addr: str) -> str:
    col, row = parse_address(addr)
    return format_address(col, row)


def expand_range(start: str, end: str):
    """All addresses in the rectangle start:end, row-major order."""
    c1, r1 = parse_address(start)
    c2, r2 = parse_address(end)
    lo_c, hi_c = min(c1, c2), max(c1, c2)
    lo_r, hi_r = min(r1, r2), max(r1, r2)
    count = (hi_c - lo_c + 1) * (hi_r - lo_r + 1)
    if count > MAX_RANGE_CELLS:
        raise FormulaParseError(
            f"range {start}:{end} spans {count} cells (limit {MAX_RANGE_CELLS})"
        )
    return [
        format_address(c, r)
        for r in range(lo_r, hi_r + 1)
        for c in range(lo_c, hi_c + 1)
    ]


# ---------------------------------------------------------------------------
# Tokenizer + parser
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(
    r"""
    (?P<ws>\s+)
  | (?P<number>[0-9]+(?:\.[0-9]*)?|\.[0-9]+)
  | (?P<string>"(?:[^"]|"")*")
  | (?P<cell>\$?[A-Za-z]{1,3}\$?[0-9]+)
  | (?P<name>[A-Za-z_][A-Za-z0-9_.]*)
  | (?P<op><=|>=|<>|[-+*/%^(),:=<>])
    """,
    re.VERBOSE,
)

FUNCTIONS = {
    "SUM", "AVERAGE", "AVG", "MIN", "MAX", "COUNT", "COUNTA",
    "ABS", "SQRT", "ROUND", "POWER", "MOD", "IF", "AND", "OR", "NOT",
}


def _tokenize(text):
    tokens = []
    pos = 0
    while pos < len(text):
        m = _TOKEN_RE.match(text, pos)
        if not m:
            raise FormulaParseError(f"unexpected character {text[pos]!r} at {pos}")
        pos = m.end()
        kind = m.lastgroup
        if kind == "ws":
            continue
        tokens.append((kind, m.group()))
    tokens.append(("end", ""))
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.i = 0

    def peek(self):
        return self.tokens[self.i]

    def next(self):
        tok = self.tokens[self.i]
        self.i += 1
        return tok

    def expect_op(self, op):
        kind, val = self.next()
        if kind != "op" or val != op:
            raise FormulaParseError(f"expected {op!r}, got {val!r}")

    def parse(self):
        node = self.parse_comparison()
        kind, val = self.peek()
        if kind != "end":
            raise FormulaParseError(f"unexpected trailing token {val!r}")
        return node

    def parse_comparison(self):
        left = self.parse_additive()
        kind, val = self.peek()
        if kind == "op" and val in ("=", "<>", "<", ">", "<=", ">="):
            self.next()
            right = self.parse_additive()
            return ("cmp", val, left, right)
        return left

    def parse_additive(self):
        node = self.parse_term()
        while True:
            kind, val = self.peek()
            if kind == "op" and val in ("+", "-"):
                self.next()
                node = ("bin", val, node, self.parse_term())
            else:
                return node

    def parse_term(self):
        node = self.parse_unary()
        while True:
            kind, val = self.peek()
            if kind == "op" and val in ("*", "/", "%"):
                self.next()
                node = ("bin", val, node, self.parse_unary())
            else:
                return node

    def parse_unary(self):
        kind, val = self.peek()
        if kind == "op" and val == "-":
            self.next()
            return ("un", "-", self.parse_unary())
        if kind == "op" and val == "+":
            self.next()
            return self.parse_unary()
        return self.parse_power()

    def parse_power(self):
        node = self.parse_primary()
        kind, val = self.peek()
        if kind == "op" and val == "^":
            self.next()
            node = ("bin", "^", node, self.parse_unary())
        return node

    def parse_primary(self):
        kind, val = self.next()
        if kind == "number":
            return ("num", float(val) if "." in val else int(val))
        if kind == "string":
            return ("str", val[1:-1].replace('""', '"'))
        if kind == "cell":
            addr = normalize_address(val)
            k2, v2 = self.peek()
            if k2 == "op" and v2 == ":":
                self.next()
                k3, v3 = self.next()
                if k3 != "cell":
                    raise FormulaParseError("range end must be a cell reference")
                return ("range", addr, normalize_address(v3))
            return ("cell", addr)
        if kind == "name":
            upper = val.upper()
            if upper in ("TRUE", "FALSE"):
                return ("bool", upper == "TRUE")
            k2, v2 = self.peek()
            if k2 == "op" and v2 == "(":
                if upper not in FUNCTIONS:
                    raise FormulaParseError(f"unknown function {val!r}")
                self.next()
                args = []
                k3, v3 = self.peek()
                if not (k3 == "op" and v3 == ")"):
                    args.append(self.parse_comparison())
                    while True:
                        k4, v4 = self.peek()
                        if k4 == "op" and v4 == ",":
                            self.next()
                            args.append(self.parse_comparison())
                        else:
                            break
                self.expect_op(")")
                return ("call", upper, args)
            raise FormulaParseError(f"unknown name {val!r}")
        if kind == "op" and val == "(":
            node = self.parse_comparison()
            self.expect_op(")")
            return node
        raise FormulaParseError(f"unexpected token {val!r}")


def parse_formula(text):
    """Parse a formula string (with or without leading '=') into an AST."""
    s = str(text).strip()
    if s.startswith("="):
        s = s[1:]
    if not s:
        raise FormulaParseError("empty formula")
    return _Parser(_tokenize(s)).parse()


def formula_references(node):
    """Set of cell addresses a formula AST reads (ranges expanded)."""
    refs = set()
    stack = [node]
    while stack:
        n = stack.pop()
        tag = n[0]
        if tag == "cell":
            refs.add(n[1])
        elif tag == "range":
            refs.update(expand_range(n[1], n[2]))
        elif tag in ("bin", "cmp"):
            stack.append(n[2])
            stack.append(n[3])
        elif tag == "un":
            stack.append(n[2])
        elif tag == "call":
            stack.extend(n[2])
    return refs


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

def _to_number(value):
    """Coerce a cell value to a number or raise a #VALUE! eval error."""
    if isinstance(value, CellError):
        raise _EvalError(value)
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        s = value.strip()
        try:
            return int(s)
        except ValueError:
            pass
        try:
            return float(s)
        except ValueError:
            raise _value(f"cannot use text {value!r} as a number")
    raise _value(f"cannot use {value!r} as a number")


def _to_bool(value):
    if isinstance(value, CellError):
        raise _EvalError(value)
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        s = value.strip().upper()
        if s == "TRUE":
            return True
        if s == "FALSE":
            return False
    raise _value(f"cannot use {value!r} as a boolean")


def _is_number_like(value):
    if isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return True
    if isinstance(value, str):
        try:
            float(value.strip())
            return True
        except ValueError:
            return False
    return False


def _compare(op, left, right):
    if isinstance(left, CellError):
        raise _EvalError(left)
    if isinstance(right, CellError):
        raise _EvalError(right)
    if _is_number_like(left) and _is_number_like(right):
        a, b = _to_number(left), _to_number(right)
    elif isinstance(left, bool) and isinstance(right, bool):
        a, b = left, right
    else:
        a, b = str(left).casefold(), str(right).casefold()
    if op == "=":
        return a == b
    if op == "<>":
        return a != b
    if op == "<":
        return a < b
    if op == ">":
        return a > b
    if op == "<=":
        return a <= b
    if op == ">=":
        return a >= b
    raise _value(f"bad comparison {op!r}")


def _round_half_up(x, digits):
    factor = 10 ** digits
    return math.floor(abs(x) * factor + 0.5) / factor * (1 if x >= 0 else -1)


def _eval(node, resolve):
    """Evaluate AST. ``resolve(addr)`` returns a value or raises _EvalError.

    Ranges resolve to lists via ``resolve_range(start, end)`` attached to
    the resolver callable as an attribute when available.
    """
    tag = node[0]
    if tag == "num":
        return node[1]
    if tag == "str":
        return node[1]
    if tag == "bool":
        return node[1]
    if tag == "cell":
        return resolve(node[1])
    if tag == "range":
        resolve_range = getattr(resolve, "range", None)
        if resolve_range is None:
            raise _value("range used outside a function")
        return resolve_range(node[1], node[2])
    if tag == "un":
        return -_to_number(_eval(node[2], resolve))
    if tag == "cmp":
        return _compare(node[1], _eval(node[2], resolve), _eval(node[3], resolve))
    if tag == "bin":
        op = node[1]
        a = _to_number(_eval(node[2], resolve))
        b = _to_number(_eval(node[3], resolve))
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            if b == 0:
                raise _div0()
            return a / b
        if op == "%":
            if b == 0:
                raise _div0()
            return a % b
        if op == "^":
            try:
                result = a ** b
            except (OverflowError, ZeroDivisionError):
                raise _num("power overflow")
            if isinstance(result, complex):
                raise _num("power result is not real")
            return result
        raise _value(f"bad operator {op!r}")
    if tag == "call":
        return _eval_call(node[1], node[2], resolve)
    raise _value(f"bad AST node {tag!r}")


def _flatten_numbers(args, resolve):
    """Numeric values from call arguments; text in ranges is skipped."""
    numbers = []
    for arg in args:
        value = _eval(arg, resolve)
        if isinstance(value, list):
            for item in value:
                if item is None:
                    continue
                if isinstance(item, CellError):
                    raise _EvalError(item)
                if _is_number_like(item):
                    numbers.append(_to_number(item))
        else:
            numbers.append(_to_number(value))
    return numbers


def _eval_call(name, args, resolve):
    if name == "IF":
        if len(args) not in (2, 3):
            raise _value("IF expects 2 or 3 arguments")
        cond = _to_bool(_eval(args[0], resolve))
        if cond:
            return _eval(args[1], resolve)
        if len(args) == 3:
            return _eval(args[2], resolve)
        return False
    if name == "AND":
        return all(_to_bool(_eval(a, resolve)) for a in args)
    if name == "OR":
        return any(_to_bool(_eval(a, resolve)) for a in args)
    if name == "NOT":
        if len(args) != 1:
            raise _value("NOT expects 1 argument")
        return not _to_bool(_eval(args[0], resolve))
    if name in ("SUM", "AVERAGE", "AVG", "MIN", "MAX", "COUNT", "COUNTA"):
        if name == "COUNTA":
            count = 0
            for arg in args:
                value = _eval(arg, resolve)
                if isinstance(value, list):
                    count += sum(1 for item in value if item is not None)
                elif value is not None:
                    count += 1
            return count
        numbers = _flatten_numbers(args, resolve)
        if name == "SUM":
            return sum(numbers)
        if name == "COUNT":
            return len(numbers)
        if name in ("AVERAGE", "AVG"):
            if not numbers:
                raise _div0()
            return sum(numbers) / len(numbers)
        if name == "MIN":
            return min(numbers) if numbers else 0
        if name == "MAX":
            return max(numbers) if numbers else 0
    if name == "ABS":
        if len(args) != 1:
            raise _value("ABS expects 1 argument")
        return abs(_to_number(_eval(args[0], resolve)))
    if name == "SQRT":
        if len(args) != 1:
            raise _value("SQRT expects 1 argument")
        x = _to_number(_eval(args[0], resolve))
        if x < 0:
            raise _num("SQRT of a negative number")
        return math.sqrt(x)
    if name == "ROUND":
        if len(args) not in (1, 2):
            raise _value("ROUND expects 1 or 2 arguments")
        x = _to_number(_eval(args[0], resolve))
        digits = int(_to_number(_eval(args[1], resolve))) if len(args) == 2 else 0
        return _round_half_up(x, digits)
    if name == "POWER":
        if len(args) != 2:
            raise _value("POWER expects 2 arguments")
        a = _to_number(_eval(args[0], resolve))
        b = _to_number(_eval(args[1], resolve))
        try:
            result = a ** b
        except (OverflowError, ZeroDivisionError):
            raise _num("power overflow")
        if isinstance(result, complex):
            raise _num("power result is not real")
        return result
    if name == "MOD":
        if len(args) != 2:
            raise _value("MOD expects 2 arguments")
        a = _to_number(_eval(args[0], resolve))
        b = _to_number(_eval(args[1], resolve))
        if b == 0:
            raise _div0()
        return a % b
    raise _EvalError(CellError("#NAME?", f"unknown function {name}"))


def evaluate_formula(text, values=None):
    """Evaluate a standalone formula against a {address: value} mapping.

    Returns the computed value, or a :class:`CellError` for division by
    zero, missing references and similar problems (never raises for those).
    Parse problems raise :class:`FormulaParseError`.
    """
    values = {normalize_address(k): v for k, v in (values or {}).items()}
    ast = parse_formula(text)

    def resolve(addr):
        if addr not in values:
            raise _ref(addr)
        return values[addr]

    def resolve_range(start, end):
        return [values.get(a) for a in expand_range(start, end)]

    resolve.range = resolve_range
    try:
        return _eval(ast, resolve)
    except _EvalError as exc:
        return exc.error


# ---------------------------------------------------------------------------
# Sheet with dependency graph + incremental recalculation
# ---------------------------------------------------------------------------

@dataclass
class RecalcReport:
    """Outcome of a (re)calculation pass."""

    recomputed: list = field(default_factory=list)  # formula cells recomputed, in order
    changed: list = field(default_factory=list)     # cells whose value changed
    cycles: list = field(default_factory=list)      # detected cycle paths

    @property
    def recomputed_count(self):
        return len(self.recomputed)


class Sheet:
    """A spreadsheet grid with formulas, dependency tracking and
    incremental recalculation.

    >>> s = Sheet()
    >>> s.set("A1", 10)
    >>> s.set("A2", "=A1*2")
    >>> s.get("A2")
    20
    >>> report = s.set("A1", 5)
    >>> s.get("A2"), report.recomputed
    (10, ['A2'])
    """

    def __init__(self, empty_as_zero=False):
        # When False (default), a single-cell reference to an unset cell is
        # a #REF! error; when True it reads as 0 (Excel-style). Ranges
        # always skip unset cells.
        self.empty_as_zero = empty_as_zero
        self._raw = {}         # addr -> raw value (formula strings keep '=')
        self._asts = {}        # addr -> AST for formula cells
        self._deps = {}        # addr -> set of addresses it reads
        self._dependents = {}  # addr -> set of addresses that read it
        self._values = {}      # addr -> computed value (or CellError)
        self._cycle_cache = None  # cached detect_cycles() result; None = stale
        self.last_report = RecalcReport()

    # -- construction helpers ------------------------------------------------

    @classmethod
    def from_grid(cls, grid, empty_as_zero=False):
        """Build a sheet from a list of row lists (A1 is grid[0][0]).

        Strings starting with '=' become formulas; numeric strings are
        converted to numbers; empty strings/None leave the cell unset.
        """
        sheet = cls(empty_as_zero=empty_as_zero)
        cells = {}
        for r, row in enumerate(grid, start=1):
            for c, value in enumerate(row, start=1):
                if value is None or value == "":
                    continue
                if isinstance(value, str) and not value.startswith("="):
                    value = _maybe_number(value)
                cells[format_address(c, r)] = value
        sheet.set_many(cells)
        return sheet

    @classmethod
    def from_dict(cls, cells, empty_as_zero=False):
        sheet = cls(empty_as_zero=empty_as_zero)
        sheet.set_many(dict(cells))
        return sheet

    # -- graph queries --------------------------------------------------------

    def dependencies(self, addr):
        """Direct dependencies of a cell (empty for value cells)."""
        return set(self._deps.get(normalize_address(addr), ()))

    def dependents(self, addr):
        """Cells that directly read this cell."""
        return set(self._dependents.get(normalize_address(addr), ()))

    def affected_by(self, addr):
        """All cells transitively downstream of ``addr`` (excluding itself)."""
        start = normalize_address(addr)
        seen = set()
        stack = list(self._dependents.get(start, ()))
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(self._dependents.get(cur, ()))
        seen.discard(start)
        return seen

    def is_formula(self, addr):
        return normalize_address(addr) in self._asts

    def formula_cells(self):
        return sorted(self._asts, key=_addr_sort_key)

    def addresses(self):
        return sorted(self._raw, key=_addr_sort_key)

    # -- cycle detection ------------------------------------------------------

    def detect_cycles(self):
        """All dependency cycles, each as a path like ['A1', 'B2', 'A1'].

        A path follows dependency edges: A1 -> B2 means A1 reads B2.
        """
        cycles = []
        state = {}  # addr -> 0 unvisited implicit, 1 on stack, 2 done
        deps_sorted = {
            addr: sorted(deps, key=_addr_sort_key)
            for addr, deps in self._deps.items()
        }
        for root in sorted(self._deps, key=_addr_sort_key):
            if state.get(root, 0) != 0:
                continue
            # Iterative DFS keeping the current path for cycle extraction.
            stack = [(root, iter(deps_sorted.get(root, ())))]
            path = [root]
            state[root] = 1
            on_path = {root}
            while stack:
                node, it = stack[-1]
                advanced = False
                for nxt in it:
                    if nxt in on_path:
                        idx = path.index(nxt)
                        cycles.append(path[idx:] + [nxt])
                    elif state.get(nxt, 0) == 0 and nxt in self._deps:
                        state[nxt] = 1
                        on_path.add(nxt)
                        path.append(nxt)
                        stack.append((nxt, iter(deps_sorted.get(nxt, ()))) )
                        advanced = True
                        break
                if not advanced:
                    state[node] = 2
                    on_path.discard(node)
                    path.pop()
                    stack.pop()
        # Deduplicate identical cycles (same rotation-insensitive node set+edges).
        unique = []
        seen = set()
        for cyc in cycles:
            key = tuple(cyc)
            if key not in seen:
                seen.add(key)
                unique.append(cyc)
        self._cycle_cache = unique
        return unique

    def check_cycles(self):
        """Raise CircularReferenceError if any cycle exists."""
        cycles = self.detect_cycles()
        if cycles:
            raise CircularReferenceError(cycles[0])
        return True

    # -- mutation + recalculation ----------------------------------------------

    def set(self, addr, value):
        """Set one cell (value or '=formula') and recalculate incrementally.

        Returns a RecalcReport listing the formula cells that were
        recomputed (only the edited cell's downstream), the cells whose
        value changed, and any dependency cycles now present.
        """
        return self.set_many({addr: value})

    def set_many(self, cells):
        """Set several cells, then recalculate the affected subgraph once."""
        edited = []
        for addr, value in cells.items():
            addr = normalize_address(addr)
            self._install(addr, value)
            edited.append(addr)
        return self._recalculate(edited)

    def clear(self, addr):
        """Remove a cell entirely; dependents recalculate (likely #REF!)."""
        addr = normalize_address(addr)
        self._uninstall(addr)
        self._raw.pop(addr, None)
        self._values.pop(addr, None)
        return self._recalculate([addr])

    def evaluate_all(self):
        """Full recalculation of every formula cell (reference behavior)."""
        return self._recalculate(list(self._raw), full=True)

    def _install(self, addr, value):
        old_refs = self._deps.get(addr)
        self._uninstall(addr)
        if isinstance(value, str) and value.startswith("="):
            ast = parse_formula(value)  # raises FormulaParseError on bad syntax
            refs = formula_references(ast)
            self._asts[addr] = ast
            self._deps[addr] = refs
            for ref in refs:
                self._dependents.setdefault(ref, set()).add(addr)
            self._raw[addr] = value
            if refs != old_refs:
                self._cycle_cache = None
        else:
            self._raw[addr] = value
            self._values[addr] = value
            if old_refs:
                self._cycle_cache = None

    def _uninstall(self, addr):
        old_refs = self._deps.pop(addr, None)
        if old_refs:
            self._cycle_cache = None
            for ref in old_refs:
                deps = self._dependents.get(ref)
                if deps is not None:
                    deps.discard(addr)
                    if not deps:
                        del self._dependents[ref]
        self._asts.pop(addr, None)

    def _recalculate(self, edited, full=False):
        # Reuse the cached cycle scan when the dependency graph is
        # unchanged (pure value edits): cycles cannot appear or vanish.
        cycles = self._cycle_cache
        if cycles is None:
            cycles = self.detect_cycles()
        cycle_members = {}
        for cyc in cycles:
            for member in cyc[:-1]:
                cycle_members.setdefault(member, cyc)

        if full:
            dirty = set(self._asts)
        else:
            # Single BFS from all edited seeds over the dependents graph
            # (union of affected_by for every seed, in O(V+E) total).
            dirty = set()
            seen = set(edited)
            stack = list(edited)
            while stack:
                cur = stack.pop()
                if cur in self._asts:
                    dirty.add(cur)
                for nxt in self._dependents.get(cur, ()):
                    if nxt not in seen:
                        seen.add(nxt)
                        stack.append(nxt)

        order = self._topo_order(dirty, cycle_members)
        report = RecalcReport(cycles=cycles)

        def resolve(addr):
            if addr in cycle_members:
                raise _EvalError(
                    CellError("#CYCLE!", "circular reference", tuple(cycle_members[addr]))
                )
            if addr not in self._raw:
                if self.empty_as_zero:
                    return 0
                raise _ref(addr)
            value = self._values.get(addr, self._raw[addr])
            if isinstance(value, CellError):
                raise _EvalError(value)
            return value

        def resolve_range(start, end):
            out = []
            for addr in expand_range(start, end):
                if addr in cycle_members:
                    raise _EvalError(
                        CellError("#CYCLE!", "circular reference", tuple(cycle_members[addr]))
                    )
                if addr not in self._raw:
                    out.append(None)
                    continue
                value = self._values.get(addr, self._raw[addr])
                if isinstance(value, CellError):
                    raise _EvalError(value)
                out.append(value)
            return out

        resolve.range = resolve_range

        for addr in order:
            old = self._values.get(addr)
            if addr in cycle_members:
                new = CellError("#CYCLE!", "circular reference", tuple(cycle_members[addr]))
            else:
                try:
                    new = _eval(self._asts[addr], resolve)
                except _EvalError as exc:
                    new = exc.error
            self._values[addr] = new
            report.recomputed.append(addr)
            if not _values_equal(old, new):
                report.changed.append(addr)
        self.last_report = report
        return report

    def _topo_order(self, dirty, cycle_members):
        """Kahn topological order over the dirty subgraph (deps first).

        Cycle members are appended at the end (they receive #CYCLE! and
        their dependents propagate it through the resolver).
        """
        indegree = {}
        for addr in dirty:
            deps_in_dirty = [d for d in self._deps.get(addr, ()) if d in dirty]
            indegree[addr] = len(deps_in_dirty)
        ready = [
            (_addr_sort_key(a), a) for a, d in indegree.items() if d == 0
        ]
        heapq.heapify(ready)
        order = []
        placed = set()
        while ready:
            _, addr = heapq.heappop(ready)
            if addr in placed:
                continue
            placed.add(addr)
            order.append(addr)
            for dep in self._dependents.get(addr, ()):
                if dep in dirty and dep not in placed:
                    indegree[dep] -= 1
                    if indegree[dep] == 0:
                        heapq.heappush(ready, (_addr_sort_key(dep), dep))
        leftovers = sorted(dirty - placed, key=_addr_sort_key)
        # Leftovers are cycle members or cells downstream of cycles. Order
        # them so non-cycle cells still evaluate after the cycle cells they
        # read: repeatedly emit cells whose dirty deps are all placed.
        remaining = set(leftovers)
        progress = True
        while remaining and progress:
            progress = False
            for addr in sorted(remaining, key=_addr_sort_key):
                deps_left = [
                    d for d in self._deps.get(addr, ())
                    if d in remaining and d not in cycle_members
                ]
                if addr in cycle_members or not deps_left:
                    order.append(addr)
                    remaining.discard(addr)
                    progress = True
        order.extend(sorted(remaining, key=_addr_sort_key))
        return order

    # -- reading ----------------------------------------------------------------

    def get(self, addr, default=None):
        """Computed value of a cell (CellError for error cells)."""
        addr = normalize_address(addr)
        if addr not in self._raw:
            return default
        return self._values.get(addr, self._raw[addr])

    def raw(self, addr, default=None):
        return self._raw.get(normalize_address(addr), default)

    def to_dict(self):
        """{address: computed value} for every set cell."""
        return {addr: self.get(addr) for addr in self.addresses()}

    def errors(self):
        """{address: CellError} for every cell currently in error."""
        return {
            addr: value
            for addr, value in self._values.items()
            if isinstance(value, CellError)
        }

    def to_grid(self):
        """Computed values as a list of row lists sized to the used range."""
        if not self._raw:
            return []
        max_col = max(parse_address(a)[0] for a in self._raw)
        max_row = max(parse_address(a)[1] for a in self._raw)
        grid = []
        for r in range(1, max_row + 1):
            row = []
            for c in range(1, max_col + 1):
                addr = format_address(c, r)
                value = self.get(addr, "")
                row.append(str(value) if isinstance(value, CellError) else value)
            grid.append(row)
        return grid

    def __getitem__(self, addr):
        return self.get(addr)

    def __setitem__(self, addr, value):
        self.set(addr, value)

    def __contains__(self, addr):
        try:
            return normalize_address(addr) in self._raw
        except ValueError:
            return False


def _addr_sort_key(addr):
    col, row = parse_address(addr)
    return (row, col)


def _values_equal(a, b):
    if isinstance(a, CellError) and isinstance(b, CellError):
        return a.code == b.code and a.path == b.path
    if isinstance(a, float) and isinstance(b, float):
        return a == b or (math.isnan(a) and math.isnan(b))
    return a == b


def _maybe_number(value):
    s = value.strip()
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s)
    except ValueError:
        return value
