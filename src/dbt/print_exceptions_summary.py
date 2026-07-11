#!/usr/bin/env python3
"""Print a summary of fct_exceptions by fault type. Read-only query
against the built DuckDB warehouse -- no ground truth involved."""

from pathlib import Path

import duckdb

DB_PATH = Path(__file__).resolve().parent.parent.parent / "output" / "b1.duckdb"
OUT_PATH = Path(__file__).resolve().parent.parent.parent / "output" / "dbt_exceptions_summary.txt"


def main() -> None:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    lines = []

    lines.append("=== fct_exceptions summary by fault type ===")
    rows = con.execute("""
        select
            fault_type,
            rule,
            count(*)                                              as n,
            round(sum(dollar_at_risk), 2)                         as dollar_at_risk,
            sum(case when status = 'open' then 1 else 0 end)      as open_count,
            sum(case when status = 'cleared' then 1 else 0 end)   as cleared_count
        from main_marts.fct_exceptions
        group by fault_type, rule
        order by rule
    """).fetchall()
    header = f"  {'fault_type':<28}{'rule':<6}{'n':<6}{'dollar_at_risk':<16}{'open':<7}{'cleared':<7}"
    lines.append(header)
    total_n, total_dollar = 0, 0.0
    for fault_type, rule, n, dollar_at_risk, open_count, cleared_count in rows:
        dollar_at_risk = float(dollar_at_risk)
        lines.append(f"  {fault_type:<28}{rule:<6}{n:<6}{dollar_at_risk:<16.2f}{open_count:<7}{cleared_count:<7}")
        total_n += n
        total_dollar += dollar_at_risk
    lines.append(f"  {'TOTAL':<28}{'':<6}{total_n:<6}{total_dollar:<16.2f}")

    lines.append("")
    lines.append("=== aging_bucket distribution (SPEC.md §3.6) ===")
    for bucket, n in con.execute("""
        select aging_bucket, count(*) from main_marts.fct_exceptions
        group by aging_bucket order by aging_bucket
    """).fetchall():
        lines.append(f"  {bucket:<10}{n}")

    lines.append("")
    n_qty = con.execute("select count(*) from main_marts.three_way_match_qty_check").fetchone()[0]
    lines.append("=== three_way_match_qty_check (defensive, unscored per SPEC.md §4.4) ===")
    lines.append(f"  rows flagged: {n_qty} (excluded from fct_exceptions and from any scoring)")

    n_total = con.execute("select count(*) from main_marts.fct_exceptions").fetchone()[0]
    lines.append("")
    lines.append(f"fct_exceptions total rows: {n_total}")

    con.close()

    report = "\n".join(lines)
    print(report)
    OUT_PATH.write_text(report + "\n")


if __name__ == "__main__":
    main()
