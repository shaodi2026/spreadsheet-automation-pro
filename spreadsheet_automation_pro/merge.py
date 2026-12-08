"""Key-aligned merge of multiple tables."""
from __future__ import annotations

def apply_column_map(headers, rows, cmap):
    if not cmap: return list(headers), [dict(r) for r in rows]
    new_headers=[cmap.get(h,h) for h in headers]
    new_rows=[]
    for r in rows:
        new_rows.append({cmap.get(k,k): v for k,v in r.items()})
    return new_headers, new_rows

def merge_tables(tables, key, join="inner", column_maps=None, conflict="first"):
    """tables: list of (headers, rows). column_maps: list of dicts or None.
    conflict: 'first' keep first, 'suffix' add _2/_3, 'error' raise."""
    if join not in ("inner","left","outer"): raise ValueError(f"bad join {join}")
    if conflict not in ("first","suffix","error"): raise ValueError(f"bad conflict {conflict}")
    if not tables: return [], []
    mapped=[]
    for i,(h,rows) in enumerate(tables):
        cmap = column_maps[i] if column_maps and i < len(column_maps) else None
        mapped.append(apply_column_map(h, rows, cmap))
    # build index per table by key (first occurrence wins within a table)
    indexes=[]
    all_keys_order=[]
    seen_keys=set()
    for h,rows in mapped:
        idx={}
        for r in rows:
            k=r.get(key,"")
            if k not in idx: idx[k]=r
            if k not in seen_keys:
                seen_keys.add(k); all_keys_order.append(k)
        indexes.append(idx)
    # decide keys
    if join=="inner":
        keys=[k for k in all_keys_order if all(k in idx for idx in indexes)]
    elif join=="left":
        keys=[r.get(key,"") for r in mapped[0][1]]
        # dedupe preserving order
        uniq=[]; s=set()
        for k in keys:
            if k not in s: s.add(k); uniq.append(k)
        keys=uniq
    else:
        keys=all_keys_order
    # output headers with conflict handling
    out_headers=[key]
    col_source={}  # output col -> (table_idx, source_col)
    for ti,(h,_) in enumerate(mapped):
        for col in h:
            if col==key: continue
            if col in col_source:
                if conflict=="error": raise ValueError(f"column conflict: {col}")
                elif conflict=="first": continue
                else:  # suffix
                    new_col=f"{col}_{ti+1}"
                    suffix=ti+1
                    while new_col in col_source:
                        suffix+=1; new_col=f"{col}_{suffix}"
                    out_headers.append(new_col); col_source[new_col]=(ti,col)
            else:
                out_headers.append(col); col_source[col]=(ti,col)
    out_rows=[]
    for k in keys:
        row={key:k}
        for out_col,(ti,src) in col_source.items():
            src_row=indexes[ti].get(k)
            row[out_col]=src_row.get(src,"") if src_row else ""
        out_rows.append(row)
    return out_headers, out_rows
