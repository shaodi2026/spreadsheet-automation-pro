"""CSV I/O helpers. Excel support is via CSV compatibility (Save As CSV).
Optional openpyxl enhancement is documented in README but not required;
this module never imports it, so the package runs with the stdlib only."""
from __future__ import annotations
import csv, json
from pathlib import Path

def read_csv(path):
    p=Path(path)
    with p.open(newline='', encoding='utf-8-sig') as f:
        reader=csv.DictReader(f)
        headers=list(reader.fieldnames or [])
        rows=[dict(r) for r in reader]
    # normalize None keys/values
    for r in rows:
        for h in headers:
            if r.get(h) is None: r[h]=""
    return headers, rows

def write_csv(path, headers, rows):
    p=Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('w', newline='', encoding='utf-8') as f:
        w=csv.DictWriter(f, fieldnames=headers, extrasaction='ignore')
        w.writeheader()
        for r in rows:
            w.writerow({h: r.get(h,"") for h in headers})

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def write_json(path, data):
    p=Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
