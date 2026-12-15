"""Load policy rules and 50,000-row claims_history into PostgreSQL."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.db import get_conn
from src.rag import DEFAULT_POLICY_RULES


def load_schema() -> None:
    schema_sql = (ROOT / "db" / "schema.sql").read_text(encoding="utf-8")
    with get_conn() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(schema_sql)


def seed_policy_rules() -> None:
    with get_conn() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                for rule in DEFAULT_POLICY_RULES:
                    cur.execute(
                        """
                        INSERT INTO policy_rules (rule_id, category, rule_type, title, rule_text, params, active)
                        VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s)
                        ON CONFLICT (rule_id) DO UPDATE SET
                            category = EXCLUDED.category,
                            rule_type = EXCLUDED.rule_type,
                            title = EXCLUDED.title,
                            rule_text = EXCLUDED.rule_text,
                            params = EXCLUDED.params,
                            active = EXCLUDED.active;
                        """,
                        (
                            rule.rule_id,
                            rule.category,
                            rule.rule_type,
                            rule.title,
                            rule.rule_text,
                            json.dumps(rule.params),
                            rule.active,
                        ),
                    )


def load_claims_history() -> None:
    hist_csv = ROOT / "data" / "raw" / "claims_history.csv"
    if not hist_csv.exists():
        raise FileNotFoundError(f"Run scripts/generate_data.py first: {hist_csv} missing")

    with get_conn() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) AS cnt FROM claims_history;")
                existing = cur.fetchone()["cnt"]
                if existing >= 50_000:
                    print(f"claims_history already loaded ({existing} rows); skipping.")
                    return

                with hist_csv.open("r", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    rows = [
                        (
                            r["employee_id"],
                            r["bill_date"],
                            r["vendor"],
                            r["bill_number"],
                            float(r["amount"]),
                            r["category"],
                        )
                        for r in reader
                    ]
                cur.executemany(
                    """
                    INSERT INTO claims_history (employee_id, bill_date, vendor, bill_number, amount, category)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT DO NOTHING;
                    """,
                    rows,
                )
    print(f"Loaded {len(rows)} rows into claims_history.")


def main() -> None:
    load_schema()
    seed_policy_rules()
    load_claims_history()
    print("Database schema, policy_rules, and claims_history seeded successfully.")


if __name__ == "__main__":
    main()
