"""Demo: v1 pipeline (merge + clean + validate + pivot + report) plus the
v2 formula engine, relational joins and incremental recalculation."""
import sys, tempfile, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from spreadsheet_automation_pro.io_utils import write_csv, read_csv
from spreadsheet_automation_pro.merge import merge_tables
from spreadsheet_automation_pro.clean import clean_pipeline
from spreadsheet_automation_pro.validate import validate_rows, format_report as vfmt
from spreadsheet_automation_pro.pivot import group_aggregate, pivot_table
from spreadsheet_automation_pro.report import compare_report, format_report
from spreadsheet_automation_pro.formula import Sheet
from spreadsheet_automation_pro.join import join_tables, JoinExplosionError

def main():
    with tempfile.TemporaryDirectory() as d:
        f1=os.path.join(d,"sales_a.csv"); f2=os.path.join(d,"sales_b.csv")
        write_csv(f1,["order_id","region","amount","date","email"],[
            {"order_id":"1","region":"North","amount":"$1,200.50","date":"2026/01/02","email":" Alice@Example.COM "},
            {"order_id":"2","region":"South","amount":"$800","date":"2026/01/03","email":"bob@example.com"},
            {"order_id":"2","region":"South","amount":"$800","date":"2026/01/03","email":"bob@example.com"},
            {"order_id":"3","region":"North","amount":"","date":"2026/01/04","email":"carol@example.com"},
        ])
        write_csv(f2,["OID","category","qty"],[
            {"OID":"1","category":"Widgets","qty":"10"},
            {"OID":"2","category":"Gadgets","qty":"5"},
            {"OID":"3","category":"Widgets","qty":"2"},
            {"OID":"4","category":"Gadgets","qty":"7"},
        ])
        h1,r1=read_csv(f1); h2,r2=read_csv(f2)
        print("=== Merge (left join, OID -> order_id) ===")
        mh,mr=merge_tables([(h1,r1),(h2,r2)],"order_id","left",column_maps=[None,{"OID":"order_id"}])
        print(f"Merged headers: {mh}")
        print(f"Merged rows: {len(mr)}")
        for r in mr: print(r)
        print("\n=== Clean ===")
        ch,cr,info=clean_pipeline(mh,mr,{"dedupe_key":"order_id","amount_cols":["amount"],"date_cols":["date"],"email_cols":["email"],"missing_strategy":"fill","defaults":{"amount":"0"}})
        print(f"Cleaned rows: {len(cr)}")
        for r in cr: print(r)
        print("\n=== Validate ===")
        rules=[{"field":"order_id","type":"not_empty"},{"field":"amount","type":"range","min":0,"max":10000},{"field":"email","type":"regex","pattern":r"@"},{"field":"order_id","type":"unique"}]
        str_rows=[{h:str(r.get(h,"")) for h in ch} for r in cr]
        res=validate_rows(str_rows,rules,strict=True)
        print(vfmt(res))
        print(f"Accepted: {len(res['accepted'])} Rejected: {len(res['rejected'])}")
        print("\n=== Pivot: sales by region ===")
        ph,pr=group_aggregate(str_rows,["region"],{"amount":"sum"})
        for r in pr: print(r)
        print("\n=== Pivot table: region x category ===")
        ph2,pr2=pivot_table(str_rows,"region","category","amount")
        print(ph2)
        for r in pr2: print(r)
        print("\n=== Comparison report ===")
        rep=compare_report(mh,mr,ch,cr,info["steps"])
        print(format_report(rep))

    print("\n=== Formulas: dependency graph + topological evaluation ===")
    sheet = Sheet()
    sheet.set_many({
        "A1": 1200.5, "A2": 800, "A3": 0,          # cleaned amounts
        "B1": 10, "B2": 5, "B3": 2,               # quantities
        "C1": "=A1*B1", "C2": "=A2*B2", "C3": "=A3*B3",
        "D1": "=SUM(C1:C3)",
        "D2": "=IF(D1>10000,\"big\",\"small\")",
        "D3": "=AVERAGE(A1:A3)",
    })
    for addr in ["C1", "C2", "C3", "D1", "D2", "D3"]:
        print(f"{addr} = {sheet.raw(addr)!r} -> {sheet.get(addr)}")
    print(f"dependencies of D1: {sorted(sheet.dependencies('D1'))}")
    print(f"dependents of A1: {sorted(sheet.dependents('A1'))}")

    print("\n=== Incremental recalculation ===")
    report = sheet.set("A3", 250)
    print(f"set A3=250 -> recomputed {report.recomputed} (count={report.recomputed_count})")
    print(f"C3={sheet.get('C3')} D1={sheet.get('D1')} D2={sheet.get('D2')} D3={sheet.get('D3')}")
    report = sheet.set("B2", 6)
    print(f"set B2=6 -> recomputed {report.recomputed} (count={report.recomputed_count})")
    print(f"D1={sheet.get('D1')} (full recalculation would recompute "
          f"{sheet.evaluate_all().recomputed_count} cells)")

    print("\n=== Cycle detection + error values ===")
    sheet.set("E1", "=F1+1")
    sheet.set("F1", "=E1+1")
    print(f"cycles: {sheet.detect_cycles()}")
    print(f"E1 -> {sheet.get('E1')}")
    sheet.set("G1", "=1/0")
    sheet.set("G2", "=Z9+1")
    print(f"G1 (=1/0) -> {sheet.get('G1')}")
    print(f"G2 (=Z9+1) -> {sheet.get('G2')}")

    print("\n=== Join: full join with suffixes + key normalization ===")
    orders = (["order_id", "region", "amount"], [
        {"order_id": "1", "region": "North", "amount": "1200.5"},
        {"order_id": "2", "region": "South", "amount": "800"},
        {"order_id": "3", "region": "North", "amount": "250"},
    ])
    shipments = (["OID", "carrier", "amount"], [
        {"OID": " 1", "carrier": "FastShip", "amount": "30"},
        {"OID": "3", "carrier": "SlowBoat", "amount": "12"},
        {"OID": "4", "carrier": "FastShip", "amount": "9"},
    ])
    jh, jr, stats = join_tables(orders, shipments, left_on="order_id",
                                right_on="OID", how="full", return_stats=True)
    print(f"Joined headers: {jh}")
    for r in jr: print(r)
    print(f"stats: matched={stats['matched_pairs']} left_only={stats['left_only']} "
          f"right_only={stats['right_only']} output={stats['output_rows']}")

    print("\n=== Join explosion guard ===")
    dup_left = (["id", "v"], [{"id": "1", "v": str(i)} for i in range(20)])
    dup_right = (["id", "w"], [{"id": "1", "w": str(i)} for i in range(20)])
    try:
        join_tables(dup_left, dup_right, on="id", max_group_product=100)
        print("unexpected: join succeeded")
    except JoinExplosionError as e:
        print(f"blocked: {e}")

if __name__=="__main__":
    main()
