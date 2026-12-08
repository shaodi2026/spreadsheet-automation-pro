"""Cleaning pipeline: dedupe, missing values, normalization, type inference."""
from __future__ import annotations
import re
from datetime import datetime

FULLWIDTH_MAP={chr(0xFF01+i): chr(0x21+i) for i in range(94)}
FULLWIDTH_MAP['\u3000']=' '
def to_halfwidth(s):
    return ''.join(FULLWIDTH_MAP.get(ch,ch) for ch in str(s))

DATE_FORMATS=["%Y-%m-%d","%Y/%m/%d","%d/%m/%Y","%m/%d/%Y","%Y-%m-%d %H:%M:%S","%d-%b-%Y","%Y.%m.%d"]
def normalize_date(v):
    s=str(v).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError: continue
    return s

def normalize_amount(v):
    s=to_halfwidth(str(v)).strip()
    s=re.sub(r'[$€¥£,，\s]','',s)
    return s

def normalize_email_phone(v, kind="email"):
    s=to_halfwidth(str(v)).strip().lower()
    s=re.sub(r'\s+','',s)
    return s

def dedupe(rows, key=None):
    seen=set(); out=[]; removed=0
    for r in rows:
        if key:
            k=r.get(key,"") if isinstance(key,str) else tuple(r.get(c,"") for c in key)
        else:
            k=tuple(sorted((str(k2),str(v)) for k2,v in r.items()))
        if k in seen: removed+=1; continue
        seen.add(k); out.append(dict(r))
    return out, removed

def handle_missing(rows, headers, strategy="drop", defaults=None):
    defaults=defaults or {}
    out=[]; affected=0
    for r in rows:
        empty=[h for h in headers if str(r.get(h,"")).strip()==""]
        if not empty:
            out.append(dict(r)); continue
        affected+=1
        if strategy=="drop":
            continue
        elif strategy=="fill":
            nr=dict(r)
            for h in empty: nr[h]=defaults.get(h,"")
            out.append(nr)
        elif strategy=="mark":
            nr=dict(r)
            for h in empty: nr[h]="__MISSING__"
            out.append(nr)
        else: raise ValueError(strategy)
    return out, affected

def normalize_rows(rows, headers, date_cols=None, amount_cols=None, email_cols=None, phone_cols=None):
    date_cols=date_cols or []; amount_cols=amount_cols or []
    email_cols=email_cols or []; phone_cols=phone_cols or []
    out=[]; changed=0
    for r in rows:
        nr={}
        row_changed=False
        for h in headers:
            v=str(r.get(h,""))
            nv=to_halfwidth(v)
            if h in date_cols and nv.strip(): nv=normalize_date(nv)
            elif h in amount_cols and nv.strip(): nv=normalize_amount(nv)
            elif h in email_cols: nv=normalize_email_phone(nv,"email")
            elif h in phone_cols: nv=normalize_email_phone(nv,"phone")
            if nv!=v: row_changed=True
            nr[h]=nv
        if row_changed: changed+=1
        out.append(nr)
    return out, changed

def _is_int(s):
    try: int(s); return True
    except: return False
def _is_float(s):
    try: float(s); return True
    except: return False
def _is_date(s):
    for fmt in DATE_FORMATS:
        try: datetime.strptime(s,fmt); return True
        except: pass
    return False
def _is_bool(s): return str(s).strip().lower() in ("true","false","yes","no","1","0")

def infer_column_type(values):
    vals=[str(v).strip() for v in values if str(v).strip()!=""]
    if not vals: return "string"
    if all(_is_int(v) for v in vals): return "int"
    if all(_is_float(v) for v in vals): return "float"
    if all(_is_date(v) for v in vals): return "date"
    if all(str(v).strip().lower() in ("true","false","yes","no") for v in vals): return "bool"
    return "string"

def infer_and_convert(rows, headers):
    types={}; failures=[]; out=[dict(r) for r in rows]
    for h in headers:
        t=infer_column_type([r.get(h,"") for r in rows])
        types[h]=t
        if t=="string": continue
        for i,r in enumerate(out):
            v=str(r.get(h,"")).strip()
            if v=="": continue
            try:
                if t=="int": r[h]=int(v)
                elif t=="float": r[h]=float(v)
                elif t=="date": r[h]=normalize_date(v)
                elif t=="bool": r[h]= v.lower() in ("true","yes","1")
            except Exception as e:
                failures.append({"row":i+1,"field":h,"value":v,"error":str(e)})
                r[h]=v
    return out, types, failures

def clean_pipeline(headers, rows, config=None):
    config=config or {}
    steps=[]
    cur=[dict(r) for r in rows]
    # normalize first
    cur, changed = normalize_rows(cur, headers, config.get("date_cols"), config.get("amount_cols"), config.get("email_cols"), config.get("phone_cols"))
    steps.append({"step":"normalize","affected":changed,"rows_after":len(cur)})
    # missing
    strategy=config.get("missing_strategy","fill")
    cur, aff = handle_missing(cur, headers, strategy, config.get("defaults"))
    steps.append({"step":f"missing:{strategy}","affected":aff,"rows_after":len(cur)})
    # dedupe
    cur, removed = dedupe(cur, config.get("dedupe_key"))
    steps.append({"step":"dedupe","affected":removed,"rows_after":len(cur)})
    # type inference
    types={}
    failures=[]
    if config.get("infer_types", True):
        cur, types, failures = infer_and_convert(cur, headers)
        steps.append({"step":"infer_types","affected":len(failures),"rows_after":len(cur)})
    return headers, cur, {"steps":steps,"types":types,"failures":failures}
