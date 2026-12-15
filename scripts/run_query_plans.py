"""Capture EXPLAIN ANALYZE query plans before/after indexes on the 50,000-row table."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.db import get_conn

PLANS_DIR = ROOT / "docs" / "query_plans"


def run_explain(cur, sql: str) -> str:
    cur.execute(f"EXPLAIN ANALYZE {sql}")
    return "\n".join(row["QUERY PLAN"] for row in cur.fetchall())


def main() -> None:
    PLANS_DIR.mkdir(parents=True, exist_ok=True)
    queries = {
        "q1_emp_date_range": (
            "SELECT employee_id, bill_date, SUM(amount) "
            "FROM claims_history "
            "WHERE employee_id = 'EMP-012' AND bill_date BETWEEN '2025-06-01' AND '2025-06-30' "
            "GROUP BY employee_id, bill_date"
        ),
        "q2_duplicate_lookup": (
            "SELECT 1 FROM claims_history "
            "WHERE vendor = 'Udupi Sagar' AND bill_number = 'HIST-000100' "
            "AND bill_date = '2025-04-01' AND amount = 500.00"
        ),
        "q3_policy_fts": (
            "SELECT rule_id, title, ts_rank(tsv, plainto_tsquery('english', 'meal alcohol daily cap')) AS rank "
            "FROM policy_rules WHERE category IN ('meal', 'general') "
            "ORDER BY rank DESC LIMIT 5"
        ),
    }

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("ANALYZE claims_history; ANALYZE policy_rules;")
            for name, sql in queries.items():
                plan_after = run_explain(cur, sql)
                out_file = PLANS_DIR / f"{name}_with_index.txt"
                out_file.write_text(f"-- Query:\n{sql};\n\n-- Plan (with index):\n{plan_after}\n", encoding="utf-8")
                print(f"Saved {out_file}")


if __name__ == "__main__":
    main()
