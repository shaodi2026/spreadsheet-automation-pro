"""Group aggregation, pivot tables, Top N."""
from __future__ import annotations

def _num(v):
    try: return float(v)
    except: return 0.0

def _agg(values, func):
    if func=="count": return len(values)
    nums=[_num(v) for v in values]
    if not nums: return 0
    if func=="sum": return sum(nums)
    if func=="avg": return sum(nums)/len(nums)
    if func=="min": return min(nums)
    if func=="max": return max(nums)
    raise ValueError(func)

def group_aggregate(rows, group_by, aggregates):
    """group_by: list[str]; aggregates: dict col->func"""
    groups={}
    order=[]
    for r in rows:
        k=tuple(str(r.get(g,"")) for g in group_by)
        if k not in groups: groups[k]=[]; order.append(k)
        groups[k].append(r)
    out=[]
    for k in order:
        row={g:k[i] for i,g in enumerate(group_by)}
        for col,func in aggregates.items():
            row[f"{col}_{func}"]=_agg([r.get(col,"") for r in groups[k]], func)
        out.append(row)
    headers=list(group_by)+[f"{c}_{f}" for c,f in aggregates.items()]
    return headers, out

def pivot_table(rows, row_dim, col_dim, value, agg="sum"):
    row_vals=[]; col_vals=[]
    cells={}
    for r in rows:
        rv=str(r.get(row_dim,"")); cv=str(r.get(col_dim,""))
        if rv not in row_vals: row_vals.append(rv)
        if cv not in col_vals: col_vals.append(cv)
        cells.setdefault((rv,cv),[]).append(r.get(value,""))
    headers=[row_dim]+col_vals
    out=[]
    for rv in row_vals:
        row={row_dim:rv}
        for cv in col_vals:
            vals=cells.get((rv,cv),[])
            row[cv]=_agg(vals,agg) if vals else 0
        out.append(row)
    return headers, out

def top_n(rows, sort_by, n=10, descending=True):
    def keyfn(r):
        v=r.get(sort_by,0)
        try: return float(v)
        except: return str(v)
    sorted_rows=sorted(rows, key=keyfn, reverse=descending)
    return sorted_rows[:n]
