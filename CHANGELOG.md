# Changelog

## 2.0.0 - 2026-12-10
- Formula engine (`spreadsheet_automation_pro.formula`): cell formulas with
  arithmetic, comparisons, parentheses, ranges and functions (SUM, AVERAGE,
  MIN, MAX, COUNT, COUNTA, ABS, SQRT, ROUND, POWER, MOD, IF, AND, OR, NOT)
- Dependency graph with topological evaluation (iterative; 10,000-cell
  chains supported) and cycle detection reporting the full cycle path
  (e.g. `A1 -> B2 -> A1`); division by zero and missing references produce
  explicit error values (`#DIV/0!`, `#REF!`, `#CYCLE!`) instead of crashing
- Incremental recalculation: editing a cell recomputes only its transitive
  dependents and reports the recomputed/changed cells; results are proven
  identical to full recalculation by randomized tests
- Relational joins (`spreadsheet_automation_pro.join`): inner / left /
  right / full, multi-column keys, differing key names per side,
  configurable key normalization (strip, case-fold, whitespace collapse,
  numeric), column-conflict suffixes, and Cartesian-explosion guards that
  reject runaway duplicate-key expansion before materializing rows
- CLI: new `join` and `sheet` subcommands (evaluate formulas in a CSV grid)
- Benchmarks in `benchmarks/bench.py`; test suite grows from 40 to 149 tests
  including randomized oracle tests (formula vs Python `eval`, join vs
  nested-loop reference, incremental vs full recalculation, cycle detection
  vs naive DFS)
- All v1 APIs unchanged (`merge_tables`, `clean_pipeline`, `validate_rows`,
  pivots, reports, scheduling)

## 0.1.0 - 2026-12-08
- Initial release: key-aligned merge (inner/left/outer, column maps, conflict policies)
- Cleaning pipeline (dedupe, missing-value strategies, normalization, type inference)
- Group aggregation, pivot tables, Top N
- Validation rule DSL with strict rejected-row output
- Schedule generation (cron, Windows Task Scheduler XML, JSON task runner)
- Before/after comparison reports
- CLI: merge / clean / pivot / validate / schedule / run-task
