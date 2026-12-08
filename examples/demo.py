"""Demo: two dirty sales CSVs -> merge + clean + validate + pivot + report."""
import sys, tempfile, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from spreadsheet_automation_pro.io_utils import write_csv, read_csv
from spreadsheet_automation_pro.merge import merge_tables
from spreadsheet_automation_pro.clean import clean_pipeline
from spreadsheet_automation_pro.validate import validate_rows, format_report as vfmt
from spreadsheet_automation_pro.pivot import group_aggregate, pivot_table
from spreadsheet_automation_pro.report import compare_report, format_report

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

if __name__=="__main__":
    main()
