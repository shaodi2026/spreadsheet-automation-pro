"""Rule DSL validation engine."""
from __future__ import annotations
import re, operator
OPS={">=":operator.ge,"<=":operator.le,">":operator.gt,"<":operator.lt,"==":operator.eq,"!=":operator.ne}

def _cmp_val(v):
    try: return float(v)
    except: return str(v)

def validate_rows(rows, rules, strict=False):
    """rules: list of dicts.
    Types: not_empty {field}, range {field,min,max}, regex {field,pattern},
    unique {field}, cross {field,op,other_field}"""
    violations=[]
    rejected_idx=set()
    # unique precompute
    unique_seen={}
    for idx,r in enumerate(rows):
        row_no=idx+1
        for rule in rules:
            field=rule.get("field","")
            t=rule.get("type")
            val=r.get(field,"")
            rule_desc=rule.get("name") or f"{t}:{field}"
            bad=False
            if t=="not_empty":
                bad = str(val).strip()==""
            elif t=="range":
                try:
                    fv=float(val)
                    if "min" in rule and fv < rule["min"]: bad=True
                    if "max" in rule and fv > rule["max"]: bad=True
                except: bad=True
            elif t=="regex":
                bad = not re.search(rule["pattern"], str(val))
            elif t=="unique":
                seen=unique_seen.setdefault(field,set())
                if str(val) in seen: bad=True
                else: seen.add(str(val))
            elif t=="cross":
                other=r.get(rule["other_field"],"")
                op=OPS[rule.get("op",">=")]
                try: bad = not op(_cmp_val(val), _cmp_val(other))
                except: bad=True
            else: raise ValueError(f"unknown rule type {t}")
            if bad:
                violations.append({"row":row_no,"field":field,"rule":rule_desc,"value":val})
                rejected_idx.add(idx)
    rejected=[rows[i] for i in sorted(rejected_idx)] if strict else []
    accepted=[r for i,r in enumerate(rows) if i not in rejected_idx] if strict else list(rows)
    return {"violations":violations,"rejected":rejected,"accepted":accepted,"valid":len(violations)==0}

def format_report(result):
    lines=[f"Violations: {len(result['violations'])}"]
    for v in result["violations"]:
        lines.append(f"row {v['row']} field={v['field']} rule={v['rule']} value={v['value']!r}")
    return "\n".join(lines)
