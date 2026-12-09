"""Performance benchmarks for spreadsheet-automation-pro v2.

Run:  PYTHONPATH=. python3 benchmarks/bench.py

Measures (median of several runs, time.perf_counter):
  1. Formula chain: build + evaluate a 10,000-cell dependency chain.
  2. Join: inner join of two 5,000-row tables on unique keys.
  3. Incremental vs full recalculation on the 10,000-cell chain
     (edit near the tail, and edit at the head).
"""
import statistics
import sys
import time

sys.path.insert(0, __file__.rsplit("/benchmarks/", 1)[0])

from spreadsheet_automation_pro.formula import Sheet
from spreadsheet_automation_pro.join import join_tables


def timed(fn, runs=7):
    samples = []
    result = None
    for _ in range(runs):
        start = time.perf_counter()
        result = fn()
        samples.append(time.perf_counter() - start)
    return statistics.median(samples), result


def build_chain(n=10_000):
    sheet = Sheet()
    cells = {"A1": 1}
    for i in range(2, n + 1):
        cells[f"A{i}"] = f"=A{i-1}+1"
    sheet.set_many(cells)
    return sheet


def bench_chain():
    def run():
        sheet = build_chain()
        assert sheet.get("A10000") == 10_000
        return sheet

    seconds, _ = timed(run, runs=5)
    return seconds


def bench_join():
    left = (["id", "name", "amt"], [
        {"id": str(i), "name": f"n{i}", "amt": str(i * 10)} for i in range(5_000)
    ])
    right = (["id", "city", "score"], [
        {"id": str(i), "city": f"c{i % 50}", "score": str(i)} for i in range(5_000)
    ])

    def run():
        _, rows = join_tables(left, right, on="id", how="inner")
        assert len(rows) == 5_000
        return rows

    seconds, _ = timed(run, runs=7)
    return seconds


def bench_incremental():
    sheet = build_chain()

    def full():
        return sheet.evaluate_all().recomputed_count

    def tail_edit():
        # A9999 feeds only A10000: incremental recomputes 1 cell.
        return sheet.set("A9999", 0).recomputed_count

    def head_edit():
        return sheet.set("A1", 2).recomputed_count

    full_s, full_n = timed(full, runs=7)
    tail_s, tail_n = timed(tail_edit, runs=7)
    head_s, head_n = timed(head_edit, runs=7)
    return (full_s, full_n), (tail_s, tail_n), (head_s, head_n)


def main():
    chain_s = bench_chain()
    join_s = bench_join()
    (full_s, full_n), (tail_s, tail_n), (head_s, head_n) = bench_incremental()

    print("spreadsheet-automation-pro v2 benchmarks (median of N runs)")
    print(f"  formula chain 10,000 cells (build+evaluate): {chain_s * 1000:8.2f} ms")
    print(f"  join 5,000 x 5,000 rows (inner, unique keys): {join_s * 1000:8.2f} ms")
    print(f"  full recalculation (10,000-cell chain):       {full_s * 1000:8.2f} ms  ({full_n} cells)")
    print(f"  incremental edit at A9999 (tail):             {tail_s * 1000:8.2f} ms  ({tail_n} cells)")
    print(f"  incremental edit at A1 (head):                {head_s * 1000:8.2f} ms  ({head_n} cells)")
    if tail_s > 0:
        print(f"  tail-edit speedup vs full: {full_s / tail_s:.1f}x")


if __name__ == "__main__":
    main()
