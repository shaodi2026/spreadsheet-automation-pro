"""Spreadsheet Automation Pro — zero-dependency CSV automation.

v2 adds a formula engine (dependency graph, cycle detection, incremental
recalculation) and full relational joins on top of the v1 pipeline
(merge, clean, pivot, validate, schedule, compare reports).
"""
__version__ = "2.0.0"

from .merge import merge_tables
from .clean import clean_pipeline
from .pivot import group_aggregate, pivot_table, top_n
from .validate import validate_rows
from .report import compare_report
from .formula import (
    Sheet,
    CellError,
    FormulaError,
    FormulaParseError,
    CircularReferenceError,
    RecalcReport,
    parse_formula,
    formula_references,
    evaluate_formula,
)
from .join import (
    join_tables,
    join_rows,
    join_many,
    JoinError,
    JoinExplosionError,
)

__all__ = [
    # v1 pipeline
    "merge_tables",
    "clean_pipeline",
    "group_aggregate",
    "pivot_table",
    "top_n",
    "validate_rows",
    "compare_report",
    # v2 formula engine
    "Sheet",
    "CellError",
    "FormulaError",
    "FormulaParseError",
    "CircularReferenceError",
    "RecalcReport",
    "parse_formula",
    "formula_references",
    "evaluate_formula",
    # v2 joins
    "join_tables",
    "join_rows",
    "join_many",
    "JoinError",
    "JoinExplosionError",
    "__version__",
]
