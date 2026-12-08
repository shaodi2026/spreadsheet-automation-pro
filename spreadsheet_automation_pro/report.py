"""Before/after comparison report."""
from __future__ import annotations
from .clean import infer_column_type

def _null_rate(rows, headers):
    rates={}
    n=len(rows) or 1
    for h in headers:
        rates[h]=sum(1 for r in rows if str(r.get(h,"")).strip()=="")/n
    return rates

def compare_report(before_headers, before_rows, after_headers, after_rows, steps=None, sample_limit=3):
    steps=steps or []
    before_types={h:infer_column_type([r.get(h,"") for r in before_rows]) for h in before_headers}
    after_types={h:infer_column_type([str(r.get(h,"")) for r in after_rows]) for h in after_headers}
    type_changes={h:(before_types.get(h), after_types.get(h)) for h in after_headers if before_types.get(h)!=after_types.get(h)}
    br=_null_rate(before_rows, before_headers); ar=_null_rate(after_rows, after_headers)
    null_changes={h:(round(br.get(h,0),4), round(ar.get(h,0),4)) for h in after_headers}
    diffs=[]
    for i in range(min(len(before_rows), len(after_rows))):
        if {k:str(v) for k,v in before_rows[i].items()} != {k:str(v) for k,v in after_rows[i].items()}:
            diffs.append({"row":i+1,"before":{k:str(v) for k,v in before_rows[i].items()},"after":{k:str(v) for k,v in after_rows[i].items()}})
            if len(diffs)>=sample_limit: break
    report={"rows_before":len(before_rows),"rows_after":len(after_rows),"cols_before":len(before_headers),"cols_after":len(after_headers),"steps":steps,"type_changes":type_changes,"null_rate_changes":null_changes,"sample_diffs":diffs}
    return report

def format_report(report):
    lines=[]
    lines.append(f"Rows: {report['rows_before']} -> {report['rows_after']}")
    lines.append(f"Cols: {report['cols_before']} -> {report['cols_after']}")
    lines.append("Steps:")
    for s in report["steps"]:
        lines.append(f"  {s.get('step')}: affected={s.get('affected')} rows_after={s.get('rows_after')}")
    lines.append(f"Type changes: {report['type_changes']}")
    lines.append(f"Null rates: {report['null_rate_changes']}")
    lines.append("Sample diffs:")
    for d in report["sample_diffs"]:
        lines.append(f"  row {d['row']}: {d['before']} -> {d['after']}")
    return "\n".join(lines)
