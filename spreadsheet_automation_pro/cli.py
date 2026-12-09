"""CLI: merge / join / sheet / clean / pivot / validate / schedule / run-task"""
from __future__ import annotations
import argparse, json, sys
from .io_utils import read_csv, write_csv, read_json
from .merge import merge_tables
from .join import join_tables, JoinError
from .formula import Sheet, CellError, FormulaParseError, format_address
from .clean import clean_pipeline
from .pivot import group_aggregate, pivot_table, top_n
from .validate import validate_rows, format_report
from .schedule import cron_expression, windows_task_xml, create_task_file, run_task, task_script_template
from .report import compare_report, format_report as fmt_compare

def _str_rows(headers, rows): return [{h:str(r.get(h,"")) for h in headers} for r in rows]

def main(argv=None):
    p=argparse.ArgumentParser(prog="spreadsheet-automation-pro")
    sub=p.add_subparsers(dest="cmd", required=True)
    m=sub.add_parser("merge"); m.add_argument("inputs", nargs="+"); m.add_argument("--key", required=True); m.add_argument("--join", default="inner"); m.add_argument("--conflict", default="first"); m.add_argument("--column-maps", default=None, help="JSON file: list of maps"); m.add_argument("-o","--output", required=True)
    c=sub.add_parser("clean"); c.add_argument("input"); c.add_argument("-o","--output", required=True); c.add_argument("--config", default=None)
    pv=sub.add_parser("pivot"); pv.add_argument("input"); pv.add_argument("--group-by", required=True); pv.add_argument("--agg", required=True, help="col:func,col:func"); pv.add_argument("--pivot-col", default=None); pv.add_argument("--value", default=None); pv.add_argument("--top", type=int, default=None); pv.add_argument("-o","--output", required=True)
    v=sub.add_parser("validate"); v.add_argument("input"); v.add_argument("--rules", required=True); v.add_argument("--strict", action="store_true"); v.add_argument("--rejected", default=None)
    s=sub.add_parser("schedule"); s.add_argument("--frequency", default="daily"); s.add_argument("--hour", type=int, default=9); s.add_argument("--minute", type=int, default=0); s.add_argument("--name", default="SpreadsheetTask"); s.add_argument("--command", default="python"); s.add_argument("--task-file", default=None); s.add_argument("--input", default=None); s.add_argument("--output", default=None)
    r=sub.add_parser("run-task"); r.add_argument("task")
    j=sub.add_parser("join", help="relational join of two CSVs (inner/left/right/full)")
    j.add_argument("left"); j.add_argument("right")
    j.add_argument("--on", default=None, help="key column(s), comma-separated")
    j.add_argument("--left-on", default=None); j.add_argument("--right-on", default=None)
    j.add_argument("--how", default="inner", choices=["inner","left","right","full","outer"])
    j.add_argument("--suffixes", default="_x,_y", help="suffixes for conflicting columns")
    j.add_argument("--casefold", action="store_true", help="match keys case-insensitively")
    j.add_argument("--numeric-keys", action="store_true", help="match keys by numeric value")
    j.add_argument("--max-group-product", type=int, default=None, help="Cartesian explosion guard per key")
    j.add_argument("-o","--output", required=True)
    sh=sub.add_parser("sheet", help="evaluate formulas in a CSV grid (cells starting with '=')")
    sh.add_argument("input"); sh.add_argument("-o","--output", required=True)
    sh.add_argument("--empty-as-zero", action="store_true", help="read unset cells as 0 instead of #REF!")
    args=p.parse_args(argv)
    if args.cmd=="merge":
        tables=[read_csv(f) for f in args.inputs]
        maps=read_json(args.column_maps) if args.column_maps else None
        h,rows=merge_tables(tables, args.key, args.join, maps, args.conflict)
        write_csv(args.output,h,rows); print(f"Merged {len(rows)} rows -> {args.output}")
    elif args.cmd=="clean":
        h,rows=read_csv(args.input); cfg=read_json(args.config) if args.config else {}
        h2,cleaned,info=clean_pipeline(h,rows,cfg)
        write_csv(args.output,h2,_str_rows(h2,cleaned))
        print(fmt_compare(compare_report(h,rows,h2,cleaned,info["steps"])))
    elif args.cmd=="pivot":
        h,rows=read_csv(args.input)
        if args.pivot_col and args.value:
            h2,out=pivot_table(rows, args.group_by, args.pivot_col, args.value)
        else:
            aggs={}
            for part in args.agg.split(","):
                col,func=part.split(":"); aggs[col]=func
            h2,out=group_aggregate(rows, args.group_by.split(","), aggs)
            if args.top:
                sort_col=list(aggs.keys())[0]+f"_{list(aggs.values())[0]}"
                out=top_n(out, sort_col, args.top)
        write_csv(args.output,h2,_str_rows(h2,out)); print(f"Wrote {len(out)} rows -> {args.output}")
    elif args.cmd=="validate":
        h,rows=read_csv(args.input); rules=read_json(args.rules)
        res=validate_rows(rows,rules,args.strict)
        print(format_report(res))
        if args.strict and args.rejected:
            write_csv(args.rejected,h,res["rejected"]); print(f"Rejected {len(res['rejected'])} rows -> {args.rejected}")
    elif args.cmd=="schedule":
        print("cron:", cron_expression(args.frequency,args.hour,args.minute))
        print(windows_task_xml(args.name,args.command,"",args.frequency,args.hour,args.minute))
        if args.task_file and args.input and args.output:
            create_task_file(args.task_file,args.input,args.output,{}, {"frequency":args.frequency,"hour":args.hour,"minute":args.minute})
            print(f"Task file -> {args.task_file}")
            print(task_script_template(args.task_file))
    elif args.cmd=="run-task":
        print(run_task(args.task))
    elif args.cmd=="join":
        left=read_csv(args.left); right=read_csv(args.right)
        on=args.on.split(",") if args.on else None
        left_on=args.left_on.split(",") if args.left_on else None
        right_on=args.right_on.split(",") if args.right_on else None
        suffixes=tuple(args.suffixes.split(",",1)) if "," in args.suffixes else (args.suffixes,args.suffixes)
        normalize={"strip":True,"casefold":args.casefold,"numeric":args.numeric_keys}
        kwargs={}
        if args.max_group_product is not None: kwargs["max_group_product"]=args.max_group_product
        try:
            h,rows,stats=join_tables(left,right,on=on,how=args.how,left_on=left_on,right_on=right_on,suffixes=suffixes,normalize=normalize,return_stats=True,**kwargs)
        except JoinError as e:
            print(f"join error: {e}", file=sys.stderr); return 2
        write_csv(args.output,h,_str_rows(h,rows))
        print(f"Joined ({stats['how']}): {stats['left_rows']} x {stats['right_rows']} -> {stats['output_rows']} rows "
              f"(matched {stats['matched_pairs']}, left-only {stats['left_only']}, right-only {stats['right_only']}) -> {args.output}")
    elif args.cmd=="sheet":
        h,rows=read_csv(args.input)
        grid=[[r.get(col,"") for col in h] for r in rows]
        try:
            sheet=Sheet.from_grid(grid, empty_as_zero=args.empty_as_zero)
        except FormulaParseError as e:
            print(f"formula error: {e}", file=sys.stderr); return 2
        out_grid=sheet.to_grid()
        # keep original header width; pad short grids
        width=len(h)
        out_rows=[]
        for row in out_grid:
            padded=list(row)+[""]*(width-len(row))
            out_rows.append({h[i]: ("" if padded[i]=="" else str(padded[i])) for i in range(width)})
        while len(out_rows)<len(rows):
            out_rows.append({col:"" for col in h})
        write_csv(args.output,h,out_rows)
        cycles=sheet.detect_cycles()
        errs=sheet.errors()
        print(f"Evaluated {len(sheet.formula_cells())} formula cells -> {args.output}")
        for cyc in cycles:
            print(f"cycle: {' -> '.join(cyc)}")
        for addr,err in sorted(errs.items()):
            print(f"error {addr}: {err}")
        if cycles or errs:
            return 1
    return 0

if __name__=="__main__": sys.exit(main())
