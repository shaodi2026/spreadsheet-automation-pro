"""Spreadsheet Automation Pro — zero-dependency CSV automation."""
__version__="0.1.0"
from .merge import merge_tables
from .clean import clean_pipeline
from .pivot import group_aggregate, pivot_table, top_n
from .validate import validate_rows
from .report import compare_report
__all__=["merge_tables","clean_pipeline","group_aggregate","pivot_table","top_n","validate_rows","compare_report","__version__"]
