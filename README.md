# Spreadsheet Automation Pro

[![Tests](https://github.com/shaodi2026/spreadsheet-automation-pro/actions/workflows/tests.yml/badge.svg)](https://github.com/shaodi2026/spreadsheet-automation-pro/actions/workflows/tests.yml) ![License: MIT](https://img.shields.io/badge/license-MIT-green) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)

Zero-dependency spreadsheet automation in pure Python: clean, merge, join, validate and summarize recurring CSV exports — and, since v2, evaluate real cell formulas with a dependency graph, cycle detection and incremental recalculation.

## Quick start (3 steps)

```bash
git clone https://github.com/shaodi2026/spreadsheet-automation-pro.git
cd spreadsheet-automation-pro
python3 examples/demo.py
```

That runs the full pipeline end to end (merge → clean → validate → pivot → report, then formulas, joins and incremental recalculation). Or use the Python API directly:

```python
from spreadsheet_automation_pro import Sheet, join_tables, clean_pipeline

sheet = Sheet()
sheet.set("A1", 1200.5)
sheet.set("A2", "=A1*2")
sheet.get("A2")            # 2401.0
report = sheet.set("A1", 10)
report.recomputed          # ['A2'] — only downstream cells recalculated
sheet.get("A2")            # 20

headers, rows = join_tables(left, right, on="order_id", how="full")
```

Requires Python 3.11+. **Zero runtime dependencies** — standard library only, nothing to install (`pip install .` also works).

## Features

| Area | What it does |
| --- | --- |
| Formulas (v2) | Cell formulas (`=A1+B2`, `=SUM(A1:A5)`, `=(A1+B2)*3^2`) parsed into a dependency graph and evaluated in topological order |
| Cycle detection (v2) | Circular references reported with the full cycle path, e.g. `A1 -> B2 -> A1`; cycle cells hold a `#CYCLE!` error value |
| Error values (v2) | Division by zero → `#DIV/0!`, missing reference → `#REF!`, bad operand → `#VALUE!` — explicit errors that propagate, never a crash |
| Incremental recalculation (v2) | Editing a cell recomputes only its transitive dependents and reports how many cells were recomputed; results identical to full recalculation |
| Joins (v2) | inner / left / right / full, multi-column keys, different key names per side, key normalization (strip / case-fold / numeric), conflict suffixes, Cartesian-explosion guards |
| Merge | Key-aligned merge of 2+ tables (inner/left/outer) with column-name mapping and conflict policies |
| Clean | Dedupe, missing-value strategies (drop/fill/mark), amount/date/email/phone normalization, type inference |
| Validate | Rule DSL (ranges, regex, uniqueness, cross-field rules) with strict rejected-row output |
| Pivot | Group aggregation (sum/avg/min/max/count), pivot tables, Top N |
| Report | Before/after comparison: row/col counts, per-step impact, type changes, null rates, sample diffs |
| Schedule | Cron expressions, Windows Task Scheduler XML, JSON task files with a runner |
| CLI | `merge`, `join`, `sheet`, `clean`, `pivot`, `validate`, `schedule`, `run-task` |

## Formulas and incremental recalculation (v2)

```python
from spreadsheet_automation_pro import Sheet

s = Sheet()
s.set_many({"A1": 1200.5, "A2": 800, "B1": "=SUM(A1:A2)", "B2": "=IF(B1>1000,\"big\",\"small\")"})
s.get("B1")                 # 2000.5
s.dependencies("B1")        # {'A1', 'A2'}
s.dependents("A1")          # {'B1'}

report = s.set("A2", 900)   # only B1 and B2 are downstream
report.recomputed           # ['B1', 'B2']
report.changed              # ['B1']  (B2 stayed "big")
s.get("B1")                 # 2100.5
```

Supported syntax: `+ - * / % ^` (right-associative power), unary minus, parentheses, comparisons (`= <> < > <= >=`), cell references (`A1`, `$A$1`), ranges (`A1:A5`), string and boolean literals, and functions `SUM`, `AVERAGE`/`AVG`, `MIN`, `MAX`, `COUNT`, `COUNTA`, `ABS`, `SQRT`, `ROUND` (half-up), `POWER`, `MOD`, `IF` (lazy — the untaken branch is not evaluated), `AND`, `OR`, `NOT`.

Errors are values, not exceptions:

```python
s.set("C1", "=1/0");  s.get("C1")        # CellError #DIV/0!
s.set("C2", "=Z9+1"); s.get("C2")        # CellError #REF!  (Z9 is unset)
s.set("E1", "=F1+1"); s.set("F1", "=E1+1")
s.detect_cycles()                        # [['E1', 'F1', 'E1']]
s.get("E1")                              # #CYCLE! (E1 -> F1 -> E1)
```

Evaluation is iterative and topological, so a 10,000-cell dependency chain evaluates without recursion limits. `Sheet(empty_as_zero=True)` switches unset-cell references to Excel-style 0 instead of `#REF!`. Ranges always skip unset cells. `evaluate_formula("=A1*2", {"A1": 21})` evaluates a standalone formula against a value mapping. The `sheet` CLI command evaluates formulas inside a CSV grid:

```bash
python3 -m spreadsheet_automation_pro.cli sheet grid.csv -o computed.csv
```

## Joins (v2)

```python
from spreadsheet_automation_pro import join_tables

headers, rows, stats = join_tables(
    orders, shipments,
    left_on="order_id", right_on="OID",   # key names may differ per side
    how="full",                            # inner | left | right | full
    suffixes=("_x", "_y"),                 # same-named columns get suffixed
    normalize={"strip": True, "casefold": False, "numeric": False},
    return_stats=True,
)
```

- Multi-column keys: `on=["region", "category"]`.
- Key normalization is configurable: whitespace stripping (on by default), case-folding, whitespace collapsing, and numeric comparison (`"01"` matches `1`). `None` keys never match (SQL-style).
- Explosion protection: if duplicated keys would expand beyond `max_group_product` (default 100,000) or `max_output_rows` (default 5,000,000), a `JoinExplosionError` is raised *before* any rows are built, naming the offending key and both group sizes.
- `join_rows` joins lists of dicts directly; `join_many` folds 3+ tables. Output order is deterministic (left order, then right-only rows).

CLI equivalent:

```bash
python3 -m spreadsheet_automation_pro.cli join orders.csv shipments.csv \
  --left-on order_id --right-on OID --how full -o joined.csv
```

## Benchmarks

Measured locally （本机实测） with `PYTHONPATH=. python3 benchmarks/bench.py` on Python 3.12.3 (x86_64), median of repeated runs:

| Benchmark | Time |
| --- | --- |
| Formula chain, 10,000 cells (build + evaluate) | 174.00 ms |
| Join 5,000 × 5,000 rows (inner, unique keys) | 16.14 ms |
| Full recalculation, 10,000-cell chain (9,999 cells) | 33.63 ms |
| Incremental edit at A9999, tail (1 cell recomputed) | 0.01 ms |
| Incremental edit at A1, head (9,997 cells recomputed) | 36.41 ms |

A tail edit is ~2,300× faster than full recalculation because only the affected downstream cells are recomputed. Absolute numbers vary by machine; rerun `benchmarks/bench.py` to measure yours.

## Real example

Run `python3 examples/demo.py`. It generates two dirty sales CSVs (duplicates, missing amounts, `$1,200.50`-style amounts, mixed dates, messy emails, mismatched key names `OID` vs `order_id`), runs the v1 pipeline, then demonstrates formulas, incremental recalculation, cycle detection, joins and the explosion guard. Real output, verbatim:

```text
=== Merge (left join, OID -> order_id) ===
Merged headers: ['order_id', 'region', 'amount', 'date', 'email', 'category', 'qty']
Merged rows: 3
{'order_id': '1', 'region': 'North', 'amount': '$1,200.50', 'date': '2026/01/02', 'email': ' Alice@Example.COM ', 'category': 'Widgets', 'qty': '10'}
{'order_id': '2', 'region': 'South', 'amount': '$800', 'date': '2026/01/03', 'email': 'bob@example.com', 'category': 'Gadgets', 'qty': '5'}
{'order_id': '3', 'region': 'North', 'amount': '', 'date': '2026/01/04', 'email': 'carol@example.com', 'category': 'Widgets', 'qty': '2'}

=== Clean ===
Cleaned rows: 3
{'order_id': 1, 'region': 'North', 'amount': 1200.5, 'date': '2026-01-02', 'email': 'alice@example.com', 'category': 'Widgets', 'qty': 10}
{'order_id': 2, 'region': 'South', 'amount': 800.0, 'date': '2026-01-03', 'email': 'bob@example.com', 'category': 'Gadgets', 'qty': 5}
{'order_id': 3, 'region': 'North', 'amount': 0.0, 'date': '2026-01-04', 'email': 'carol@example.com', 'category': 'Widgets', 'qty': 2}

=== Validate ===
Violations: 0
Accepted: 3 Rejected: 0

=== Pivot: sales by region ===
{'region': 'North', 'amount_sum': 1200.5}
{'region': 'South', 'amount_sum': 800.0}

=== Pivot table: region x category ===
['region', 'Widgets', 'Gadgets']
{'region': 'North', 'Widgets': 1200.5, 'Gadgets': 0}
{'region': 'South', 'Widgets': 0, 'Gadgets': 800.0}

=== Comparison report ===
Rows: 3 -> 3
Cols: 7 -> 7
Steps:
  normalize: affected=3 rows_after=3
  missing:fill: affected=1 rows_after=3
  dedupe: affected=0 rows_after=3
  infer_types: affected=0 rows_after=3
Type changes: {'amount': ('string', 'float')}
Null rates: {'order_id': (0.0, 0.0), 'region': (0.0, 0.0), 'amount': (0.3333, 0.0), 'date': (0.0, 0.0), 'email': (0.0, 0.0), 'category': (0.0, 0.0), 'qty': (0.0, 0.0)}
Sample diffs:
  row 1: {'order_id': '1', 'region': 'North', 'amount': '$1,200.50', 'date': '2026/01/02', 'email': ' Alice@Example.COM ', 'category': 'Widgets', 'qty': '10'} -> {'order_id': '1', 'region': 'North', 'amount': '1200.5', 'date': '2026-01-02', 'email': 'alice@example.com', 'category': 'Widgets', 'qty': '10'}
  row 2: {'order_id': '2', 'region': 'South', 'amount': '$800', 'date': '2026/01/03', 'email': 'bob@example.com', 'category': 'Gadgets', 'qty': '5'} -> {'order_id': '2', 'region': 'South', 'amount': '800.0', 'date': '2026-01-03', 'email': 'bob@example.com', 'category': 'Gadgets', 'qty': '5'}
  row 3: {'order_id': '3', 'region': 'North', 'amount': '', 'date': '2026/01/04', 'email': 'carol@example.com', 'category': 'Widgets', 'qty': '2'} -> {'order_id': '3', 'region': 'North', 'amount': '0.0', 'date': '2026-01-04', 'email': 'carol@example.com', 'category': 'Widgets', 'qty': '2'}

=== Formulas: dependency graph + topological evaluation ===
C1 = '=A1*B1' -> 12005.0
C2 = '=A2*B2' -> 4000
C3 = '=A3*B3' -> 0
D1 = '=SUM(C1:C3)' -> 16005.0
D2 = '=IF(D1>10000,"big","small")' -> big
D3 = '=AVERAGE(A1:A3)' -> 666.8333333333334
dependencies of D1: ['C1', 'C2', 'C3']
dependents of A1: ['C1', 'D3']

=== Incremental recalculation ===
set A3=250 -> recomputed ['C3', 'D1', 'D2', 'D3'] (count=4)
C3=500 D1=16505.0 D2=big D3=750.1666666666666
set B2=6 -> recomputed ['C2', 'D1', 'D2'] (count=3)
D1=17305.0 (full recalculation would recompute 6 cells)

=== Cycle detection + error values ===
cycles: [['E1', 'F1', 'E1']]
E1 -> #CYCLE! (E1 -> F1 -> E1)
G1 (=1/0) -> #DIV/0!
G2 (=Z9+1) -> #REF!

=== Join: full join with suffixes + key normalization ===
Joined headers: ['order_id', 'region', 'amount_x', 'carrier', 'amount_y']
{'order_id': '1', 'region': 'North', 'amount_x': '1200.5', 'carrier': 'FastShip', 'amount_y': '30'}
{'order_id': '2', 'region': 'South', 'amount_x': '800', 'carrier': '', 'amount_y': ''}
{'order_id': '3', 'region': 'North', 'amount_x': '250', 'carrier': 'SlowBoat', 'amount_y': '12'}
{'order_id': '4', 'region': '', 'amount_x': '', 'carrier': 'FastShip', 'amount_y': '9'}
stats: matched=2 left_only=1 right_only=1 output=4

=== Join explosion guard ===
blocked: key ('1',) would expand to 400 rows (20 left x 20 right), limit is 100
```

## Pipeline configuration (v1)

The cleaning pipeline is configured with a JSON object (also embedded in scheduled task files):

```json
{
  "dedupe_key": "order_id",
  "amount_cols": ["amount"],
  "date_cols": ["date"],
  "email_cols": ["email"],
  "phone_cols": [],
  "missing_strategy": "fill",
  "defaults": {"amount": "0"},
  "infer_types": true
}
```

- `missing_strategy`: `drop` | `fill` (with `defaults`) | `mark` (`__MISSING__`)
- Normalization: multi-format dates → `YYYY-MM-DD`; amounts strip `$€¥£`, commas, spaces; emails/phones lowercased and space-stripped; full-width → half-width characters.
- Type inference per column: `int` / `float` / `date` / `bool` / `string`; conversion failures keep the original value and are recorded.

CLI pipeline:

```bash
python3 -m spreadsheet_automation_pro.cli merge a.csv b.csv --key order_id --join left -o merged.csv
python3 -m spreadsheet_automation_pro.cli clean merged.csv -o clean.csv --config pipeline.json
python3 -m spreadsheet_automation_pro.cli pivot clean.csv --group-by region --agg amount:sum -o summary.csv
python3 -m spreadsheet_automation_pro.cli validate clean.csv --rules rules.json --strict --rejected rejected.csv
python3 -m spreadsheet_automation_pro.cli schedule --frequency daily --hour 9 --task-file task.json --input in.csv --output out.csv
python3 -m spreadsheet_automation_pro.cli run-task task.json
```

### Merge options

- `join`: `inner` | `left` | `outer` (key-aligned; first occurrence wins per table)
- `column_maps`: per-table `{"OID": "order_id"}` mappings to standard columns
- `conflict`: `first` (keep first) | `suffix` (`v_2`, …) | `error`

For true relational semantics (duplicate keys expand, right/full joins, explosion guards) use the v2 `join_tables` / `join` CLI instead.

### Validation rule DSL

```json
[
  {"field": "order_id", "type": "not_empty"},
  {"field": "amount", "type": "range", "min": 0, "max": 10000},
  {"field": "email", "type": "regex", "pattern": "@"},
  {"field": "order_id", "type": "unique"},
  {"field": "end", "type": "cross", "op": ">=", "other_field": "start"}
]
```

Reports list every violation as row / field / rule / value. With `--strict`, violating rows are written to a rejected-rows file.

### Scheduling and comparison reports

`schedule` generates a cron expression, a Windows Task Scheduler XML fragment, a JSON task file serializing the pipeline config, and a runnable task-script template. `run-task` executes the task file. Every clean run can emit a before/after report: row/column counts, per-step affected rows, type changes, null-rate changes, and sample diffs.

### Excel files

This package is CSV-first. For `.xlsx` files, use **Save As → CSV** in Excel/Google Sheets, then run the pipeline. The code never imports `openpyxl` and runs with the standard library only.

## How this differs from similar tools

- **vs pandas**: pandas is far more powerful for analysis, but it is a heavy dependency and its `merge` happily explodes on duplicate keys without warning. This tool is zero-dependency (stdlib only), CSV-first, and its join refuses runaway Cartesian expansion up front with a named key and counts. It also evaluates spreadsheet formulas, which pandas does not.
- **vs openpyxl**: openpyxl reads/writes `.xlsx` files but does not calculate formulas — it returns cached values written by Excel. This engine actually computes formula results, tracks dependencies, and reports cycle paths; it works on CSV grids and in-memory sheets rather than the xlsx format.
- **vs formula-evaluation libraries (e.g. `formulas`, `xlcalculator`)**: those focus on reproducing Excel workbooks. This engine is smaller and opinionated: explicit error values instead of silent zeros, incremental recalculation with an auditable recomputed-cell report, and randomized oracle tests proving incremental results equal full recalculation.
- **vs hand-rolled scripts**: the recurring chores (dedupe, normalization, validation, scheduling, before/after reports) come as one tested pipeline instead of copy-pasted snippets.

## Limitations

- CSV-first: native `.xlsx` reading is out of scope for the core (Save As CSV).
- In-memory processing: very large files (millions of rows) are held in memory as lists of dicts; split huge exports before processing.
- Formula coverage is a deliberate subset of Excel: no array formulas, no external workbook references, no text functions beyond literals and comparisons; ranges are capped at 200,000 cells.
- Type inference is heuristic and conservative: ambiguous columns stay `string`.
- Date parsing covers common formats (`%Y-%m-%d`, `%Y/%m/%d`, `%d/%m/%Y`, `%m/%d/%Y`, `%Y.%m.%d`, etc.); exotic formats need pre-normalization.

## Tests

```bash
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

149 tests, all passing: the 40 v1 tests (merge alignment, cleaning rules, pivot correctness, validation interception, comparison reports, randomized invariants) plus 109 v2 tests — formula parsing/evaluation/error semantics, cycle paths, all four join types with normalization and explosion guards, incremental-recalculation accounting, CLI subcommands, and randomized oracle tests (formula evaluation vs Python `eval` on generated expressions, joins vs a naive nested-loop reference, incremental vs full recalculation on random DAGs, cycle detection vs naive DFS).

## FAQ

### How do I merge and clean weekly CSV exports from different systems?

Use the merge command to join exports on a key (mismatched key names like OID vs order_id can be mapped), then clean with a JSON config that dedupes rows and normalizes amounts, dates, and emails. The demo runs this end to end on two dirty sales CSVs and prints a comparison report.

### What is the difference between `merge` and the new `join`?

`merge` is the v1 key-aligned combiner: one output row per key, first occurrence wins inside each table. `join` is a true relational join: duplicate keys expand into multiple rows, all four join types (inner/left/right/full) are supported, keys can be multi-column and normalized, and an explosion guard stops accidental Cartesian blow-ups before they happen.

### How does incremental recalculation know what to recompute?

Every formula's references are extracted into a dependency graph (cell → cells it reads, plus the reverse map). When you set a cell, the engine walks the reverse map to find all transitive dependents and recomputes exactly those formula cells in topological order. The returned `RecalcReport` lists the recomputed and changed cells, so the work is auditable — and randomized tests prove the result always matches a full recalculation.

### What happens when my formulas form a cycle, or divide by zero?

Nothing crashes. Cycle members get a `#CYCLE!` error value carrying the full cycle path (for example `E1 -> F1 -> E1`), division by zero gives `#DIV/0!`, and a reference to an unset cell gives `#REF!`. Errors propagate to dependent cells, and `sheet.errors()` lists every cell currently in error. Fix the cause and the downstream cells recalculate back to normal values.

### Can it evaluate formulas that are already in my CSV file?

Yes — the `sheet` CLI command reads a CSV grid, treats cells starting with `=` as formulas, evaluates them with the dependency graph, and writes the computed values to a new CSV. It prints any cycles and errors it finds and exits non-zero in that case, so it can gate a pipeline.

### How do I stop bad rows from reaching my reports?

Run validate with a rules file (value ranges, required fields, cross-field rules like end >= start). In strict mode invalid rows are rejected to a separate file with reasons, so reports only ever see clean data.

### Can it run on a schedule?

Yes — the schedule command creates a task file (daily/weekly, chosen hour) and run-task executes it, producing the cleaned output plus a before/after report each run. Pair it with cron or Windows Task Scheduler.

### Does it work with Excel .xlsx files?

It is CSV-first by design: use Save As → CSV in Excel/Google Sheets, then run the pipeline. The tool never depends on openpyxl, which keeps it installable anywhere Python 3.11+ runs.

## Service delivery: Fiverr & Gumroad

This repo is the delivery engine behind a spreadsheet data-cleaning service:

- **Fiverr data-cleaning gigs**: client CSV/Excel exports are run through a configured pipeline (merge → clean → validate → pivot), and the client receives the cleaned file plus the before/after comparison report as proof of work. Rejected rows (strict mode) are returned for client review instead of being silently dropped.
- **Gumroad cleaning template pack**: the JSON pipeline configs, validation rule sets, and scheduled task templates in this repo form the core of a downloadable template pack (sales cleanup, finance reconciliation, ops reporting), so buyers can rerun the same pipelines on their own exports.

Service model: configure once per client data shape, then rerun deterministically every period — the same code path powers one-off gigs and recurring scheduled jobs.

## Roadmap

- Streaming reader for very large CSVs
- More formula functions (text and date functions) behind the same dependency engine
- Optional `openpyxl` reader behind a feature flag (core stays dependency-free)
- HTML rendering of comparison reports
- Additional aggregations (median, weighted average)

## License

MIT — see [LICENSE](LICENSE).

---

*Need this adapted to your files and rules, or done for you? Custom service: [Data Cleaning — Excel/CSV to analysis-ready files](https://www.fiverr.com/dishaodev/clean-your-messy-excel-or-csv-data-and-return-a-tidy-analysis-ready-file) (from $30). Related open-source tools: [data-quality-checker](https://github.com/shaodi2026/data-quality-checker), [mcp-csv-cleaner](https://github.com/shaodi2026/mcp-csv-cleaner), [sales-report-automation](https://github.com/shaodi2026/sales-report-automation).*
