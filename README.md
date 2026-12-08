# Spreadsheet Automation Pro

[![Tests](https://github.com/xx6708603-sys/spreadsheet-automation-pro/actions/workflows/tests.yml/badge.svg)](https://github.com/xx6708603-sys/spreadsheet-automation-pro/actions/workflows/tests.yml) ![License: MIT](https://img.shields.io/badge/license-MIT-green) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)

Zero-dependency Python 3.11+ automation for recurring spreadsheet chores. Built for ops, finance, and admin teams who clean, merge, validate, and summarize the same CSV exports every week — and want a repeatable pipeline instead of manual copy-paste.

## Use cases

- **Ops**: merge weekly exports from different systems, dedupe, and produce region/category summaries.
- **Finance**: normalize amounts and dates, validate ranges and cross-field rules (`end >= start`), reject bad rows before they reach a report.
- **Admin**: scheduled cleanup jobs (cron / Windows Task Scheduler) that run the same pipeline on a cadence and emit a before/after report.

## Install

```bash
pip install .
# or run directly from the repo root — no dependencies required
python3 -m spreadsheet_automation_pro.cli --help
```

Requires Python 3.11+. **Zero runtime dependencies** (standard library only: `csv`, `json`, `re`, `datetime`, `argparse`).

### Excel files

This package is CSV-first. For `.xlsx` files, use **Save As → CSV** in Excel/Google Sheets, then run the pipeline. An optional `openpyxl` enhancement can be added by users for direct `.xlsx` reading, but the code does not depend on it and automatically falls back to the CSV path when it is absent (it is never imported).

## Quick start

```bash
# Merge two tables on a key
python3 -m spreadsheet_automation_pro.cli merge a.csv b.csv --key order_id --join left -o merged.csv

# Clean with a JSON config
python3 -m spreadsheet_automation_pro.cli clean merged.csv -o clean.csv --config pipeline.json

# Pivot / group summary
python3 -m spreadsheet_automation_pro.cli pivot clean.csv --group-by region --agg amount:sum -o summary.csv

# Validate
python3 -m spreadsheet_automation_pro.cli validate clean.csv --rules rules.json --strict --rejected rejected.csv

# Schedule
python3 -m spreadsheet_automation_pro.cli schedule --frequency daily --hour 9 --task-file task.json --input in.csv --output out.csv
python3 -m spreadsheet_automation_pro.cli run-task task.json
```

Or use the Python API:

```python
from spreadsheet_automation_pro import merge_tables, clean_pipeline, validate_rows
```

## Real example

Run `python3 examples/demo.py`. It generates two dirty sales CSVs (duplicates, missing amounts, `$1,200.50`-style amounts, mixed dates, messy emails, mismatched key names `OID` vs `order_id`) and runs merge + clean + validate + pivot + comparison report end to end. Real output:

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
```

## Pipeline configuration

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

### Merge options

- `join`: `inner` | `left` | `outer` (key-aligned)
- `column_maps`: per-table `{"OID": "order_id"}` mappings to standard columns
- `conflict`: `first` (keep first) | `suffix` (`v_2`, …) | `error`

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

### Scheduling

`schedule` generates a cron expression, a Windows Task Scheduler XML fragment, a JSON task file serializing the pipeline config, and a runnable task-script template. `run-task` executes the task file.

### Comparison report

Every clean run can emit a before/after report: row/column counts, per-step affected rows, type changes, null-rate changes, and sample diffs.

## Limitations

- CSV-first: native `.xlsx` reading is out of scope for the core (Save As CSV; optional `openpyxl` enhancement is user-side).
- In-memory processing: very large files (millions of rows) are held in memory as lists of dicts; split huge exports before processing.
- Type inference is heuristic and conservative: ambiguous columns stay `string`.
- Date parsing covers common formats (`%Y-%m-%d`, `%Y/%m/%d`, `%d/%m/%Y`, `%m/%d/%Y`, `%Y.%m.%d`, etc.); exotic formats need pre-normalization.

## Service delivery: Fiverr & Gumroad

This repo is the delivery engine behind a spreadsheet data-cleaning service:

- **Fiverr data-cleaning gigs**: client CSV/Excel exports are run through a configured pipeline (merge → clean → validate → pivot), and the client receives the cleaned file plus the before/after comparison report as proof of work. Rejected rows (strict mode) are returned for client review instead of being silently dropped.
- **Gumroad cleaning template pack**: the JSON pipeline configs, validation rule sets, and scheduled task templates in this repo form the core of a downloadable template pack (sales cleanup, finance reconciliation, ops reporting), so buyers can rerun the same pipelines on their own exports.

Service model: configure once per client data shape, then rerun deterministically every period — the same code path powers one-off gigs and recurring scheduled jobs.

## Roadmap

- Streaming reader for very large CSVs
- Optional `openpyxl` reader behind a feature flag (core stays dependency-free)
- More date formats and locale-aware amount parsing
- HTML rendering of comparison reports
- Additional aggregations (median, weighted average)

## Tests

```bash
python3 -m unittest discover -s tests -v
```

40 tests cover merge alignment, cleaning rules, pivot correctness, validation interception, comparison reports, and randomized invariant checks (no duplicate keys after dedupe, aggregate totals conserved, manual-truth comparisons).

## License

MIT — see [LICENSE](LICENSE).


## FAQ
### How do I merge and clean weekly CSV exports from different systems?

Use the merge command to join exports on a key (mismatched key names like OID vs order_id can be mapped), then clean with a JSON config that dedupes rows and normalizes amounts, dates, and emails. The demo runs this end to end on two dirty sales CSVs and prints a comparison report.
### How do I stop bad rows from reaching my reports?

Run validate with a rules file (value ranges, required fields, cross-field rules like end >= start). In strict mode invalid rows are rejected to a separate file with reasons, so reports only ever see clean data.
### Can it run on a schedule?

Yes — the schedule command creates a task file (daily/weekly, chosen hour) and run-task executes it, producing the cleaned output plus a before/after report each run. Pair it with cron or Windows Task Scheduler.
### Does it work with Excel .xlsx files?

It is CSV-first by design: use Save As → CSV in Excel/Google Sheets, then run the pipeline. An optional openpyxl enhancement can be added by users, but the tool never depends on it.
---

*Need this adapted to your files and rules, or done for you? Custom service: [Data Cleaning — Excel/CSV to analysis-ready files](https://www.fiverr.com/dishaodev/clean-your-messy-excel-or-csv-data-and-return-a-tidy-analysis-ready-file) (from $30). Related open-source tools: [data-quality-checker](https://github.com/xx6708603-sys/data-quality-checker), [mcp-csv-cleaner](https://github.com/xx6708603-sys/mcp-csv-cleaner), [sales-report-automation](https://github.com/xx6708603-sys/sales-report-automation).*
