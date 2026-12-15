"""Capture BEFORE and AFTER EXPLAIN ANALYZE query plans + stretch partition pruning."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.db import get_conn

PLANS_DIR = ROOT / "docs" / "query_plans"


def run_explain(cur, sql: str) -> str:
    cur.execute(f"EXPLAIN (ANALYZE, BUFFERS) {sql}")
    return "\n".join(row["QUERY PLAN"] for row in cur.fetchall())


def main() -> None:
    PLANS_DIR.mkdir(parents=True, exist_ok=True)
    queries = {
        "q1_emp_date_range": (
            "idx_claims_history_emp_date",
            "SELECT employee_id, bill_date, SUM(amount) "
            "FROM claims_history "
            "WHERE employee_id = 'EMP-012' AND bill_date BETWEEN '2025-06-01' AND '2025-06-30' "
            "GROUP BY employee_id, bill_date",
        ),
        "q2_duplicate_lookup": (
            "idx_claims_history_unique_duplicate",
            "SELECT 1 FROM claims_history "
            "WHERE vendor = 'Udupi Sagar' AND bill_number = 'HIST-000100' "
            "AND bill_date = '2025-04-01' AND amount = 500.00",
        ),
        "q3_policy_fts": (
            "idx_policy_rules_tsv_gin",
            "SELECT rule_id, title, ts_rank(tsv, websearch_to_tsquery('english', 'meal OR alcohol OR cap')) AS rank "
            "FROM policy_rules "
            "WHERE active = TRUE AND category IN ('meal', 'general') "
            "AND tsv @@ websearch_to_tsquery('english', 'meal OR alcohol OR cap') "
            "ORDER BY rank DESC LIMIT 5",
        ),
    }

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("ANALYZE claims_history; ANALYZE policy_rules;")

        for name, (idx_name, sql) in queries.items():
            # AFTER (with index)
            with conn.cursor() as cur:
                plan_after = run_explain(cur, sql)
                forced_idx_note = ""
                if name == "q3_policy_fts":
                    cur.execute("BEGIN;")
                    cur.execute("SET LOCAL enable_seqscan = off;")
                    forced_idx = run_explain(cur, sql)
                    cur.execute("ROLLBACK;")
                    forced_idx_note = (
                        "\n-- Note: policy_rules has only 15 rows so PostgreSQL prefers Seq Scan by cost.\n"
                        "-- With enable_seqscan = off, GIN index usage is verified:\n"
                        f"{forced_idx}\n"
                    )

            # BEFORE (inside rolled-back transaction dropping only the target index)
            with conn.cursor() as cur:
                cur.execute("BEGIN;")
                cur.execute(f"DROP INDEX IF EXISTS {idx_name};")
                plan_before = run_explain(cur, sql)
                cur.execute("ROLLBACK;")

            out_file = PLANS_DIR / f"{name}_before_after.txt"
            out_file.write_text(
                f"-- Query:\n{sql};\n\n"
                f"-- BEFORE (without {idx_name}):\n{plan_before}\n\n"
                f"-- AFTER (with {idx_name}):\n{plan_after}\n"
                f"{forced_idx_note}",
                encoding="utf-8",
            )
            print(f"Saved {out_file}")

        # Stretch: Declarative Partitioning with Partition Pruning
        part_sql = (ROOT / "db" / "partition_demo.sql").read_text(encoding="utf-8")
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(part_sql)
                part_query = (
                    "SELECT employee_id, bill_date, SUM(amount) "
                    "FROM claims_history_part "
                    "WHERE employee_id = 'EMP-012' AND bill_date BETWEEN '2025-08-01' AND '2025-08-31' "
                    "GROUP BY employee_id, bill_date"
                )
                part_plan = run_explain(cur, part_query)
                part_file = PLANS_DIR / "q4_partition_pruning.txt"
                part_file.write_text(
                    f"-- Stretch Partitioned Query (only 2025_h2 partition scanned; 2025_h1 and 2026_h1 pruned):\n"
                    f"{part_query};\n\n{part_plan}\n",
                    encoding="utf-8",
                )
                print(f"Saved {part_file}")


if __name__ == "__main__":
    main()
