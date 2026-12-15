from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import date
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from src.config import get_settings
from src.models import BillExtraction, ClaimRequest, DecisionResponse, PolicyRule


@contextmanager
def get_conn() -> Iterator[psycopg.Connection]:
    settings = get_settings()
    conn = psycopg.connect(settings.database_url, row_factory=dict_row)
    try:
        yield conn
    finally:
        conn.close()


def check_health() -> bool:
    try:
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
        return True
    except Exception:
        return False


def retrieve_policy_rules_db(query_text: str, category: str | None, top_k: int = 5) -> list[PolicyRule]:
    """Retrieve top policy rules filtered by category and ranked with PostgreSQL FTS."""
    sql = """
        SELECT rule_id, category, rule_type, title, rule_text, params, active,
               ts_rank(tsv, plainto_tsquery('english', %s::text)) AS rank
        FROM policy_rules
        WHERE active = TRUE
          AND (%s::varchar IS NULL OR category IN (%s::varchar, 'general'))
        ORDER BY (CASE WHEN category = %s::varchar THEN 1 ELSE 0 END) DESC, rank DESC, rule_id ASC
        LIMIT %s;
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (query_text, category, category, category, top_k))
            rows = cur.fetchall()
    return [PolicyRule(**{k: r[k] for k in ("rule_id", "category", "rule_type", "title", "rule_text", "params", "active")}) for r in rows]


def get_daily_meal_total_sql(employee_id: str, bill_date: date) -> float:
    """
    Compute existing daily meal total for an employee on a given date using SQL window function.
    """
    sql = """
        WITH combined AS (
            SELECT employee_id, bill_date, amount
            FROM bills
            WHERE category = 'meal' AND employee_id = %s AND bill_date = %s
            UNION ALL
            SELECT employee_id, bill_date, amount
            FROM claims_history
            WHERE category = 'meal' AND employee_id = %s AND bill_date = %s
        ),
        windowed AS (
            SELECT SUM(amount) OVER (PARTITION BY employee_id, bill_date) AS day_total
            FROM combined
        )
        SELECT COALESCE(MAX(day_total), 0.0) AS day_total FROM windowed;
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (employee_id, bill_date, employee_id, bill_date))
            row = cur.fetchone()
    return float(row["day_total"]) if row else 0.0


def check_duplicate_bill_sql(
    vendor: str | None,
    bill_number: str | None,
    bill_date: date | None,
    amount: float | None,
) -> bool:
    if not (vendor and bill_number and bill_date and amount is not None):
        return False
    sql = """
        SELECT 1 FROM bills
        WHERE vendor = %s AND bill_number = %s AND bill_date = %s AND amount = %s
        UNION ALL
        SELECT 1 FROM claims_history
        WHERE vendor = %s AND bill_number = %s AND bill_date = %s AND amount = %s
        LIMIT 1;
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql,
                (vendor, bill_number, bill_date, amount, vendor, bill_number, bill_date, amount),
            )
            return cur.fetchone() is not None


def save_claim_and_decision_acid(
    claim: ClaimRequest,
    extraction: BillExtraction,
    result: DecisionResponse,
) -> None:
    """Persist employee, claim, bill (if valid), decision, and audit_log in one ACID transaction."""
    with get_conn() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO employees (employee_id, full_name, grade)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (employee_id) DO NOTHING;
                    """,
                    (claim.employee_id, f"Employee {claim.employee_id}", claim.grade),
                )
                cur.execute(
                    """
                    INSERT INTO claims (claim_id, employee_id, trip_purpose, travel_start_date, travel_end_date, prior_approval_id)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (claim_id) DO NOTHING;
                    """,
                    (
                        claim.claim_id,
                        claim.employee_id,
                        claim.trip_purpose,
                        claim.travel_start_date,
                        claim.travel_end_date,
                        claim.prior_approval_id,
                    ),
                )

                bill_id_for_decision: str | None = None
                if (
                    extraction.vendor
                    and extraction.bill_number
                    and extraction.bill_date
                    and extraction.amount is not None
                    and extraction.category
                    and result.primary_rule_id != "G-3"
                ):
                    cur.execute(
                        """
                        INSERT INTO bills (
                            bill_id, claim_id, employee_id, vendor, bill_number, bill_date,
                            bill_time, amount, category, gst_number, raw_text, raw_extracted
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                        ON CONFLICT DO NOTHING
                        RETURNING bill_id;
                        """,
                        (
                            claim.bill_id,
                            claim.claim_id,
                            claim.employee_id,
                            extraction.vendor,
                            extraction.bill_number,
                            extraction.bill_date,
                            extraction.bill_time,
                            extraction.amount,
                            extraction.category,
                            extraction.gst_number,
                            claim.bill_text,
                            json.dumps(extraction.model_dump(mode="json")),
                        ),
                    )
                    inserted = cur.fetchone()
                    if inserted:
                        bill_id_for_decision = inserted["bill_id"]

                cur.execute(
                    """
                    INSERT INTO decisions (
                        claim_id, bill_id, decision, primary_rule_id, reason,
                        evidence, retrieved_rule_ids, model_version
                    )
                    VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s);
                    """,
                    (
                        claim.claim_id,
                        bill_id_for_decision,
                        result.decision,
                        result.primary_rule_id,
                        result.reason,
                        json.dumps(result.evidence, default=str),
                        result.retrieved_rule_ids,
                        result.model_version,
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO audit_log (claim_id, event_type, payload)
                    VALUES (%s, %s, %s::jsonb);
                    """,
                    (
                        claim.claim_id,
                        "decision_recorded",
                        json.dumps(
                            {
                                "bill_id": claim.bill_id,
                                "decision": result.decision,
                                "primary_rule_id": result.primary_rule_id,
                                "guardrail_notes": result.guardrail_notes,
                            }
                        ),
                    ),
                )


def fetch_claim_by_id(claim_id: str) -> dict[str, Any] | None:
    sql = """
        SELECT c.claim_id, c.employee_id, c.trip_purpose, c.travel_start_date, c.travel_end_date,
               c.prior_approval_id, d.decision, d.primary_rule_id, d.reason, d.evidence,
               d.retrieved_rule_ids, d.model_version, d.decided_at
        FROM claims c
        LEFT JOIN decisions d ON d.claim_id = c.claim_id
        WHERE c.claim_id = %s
        ORDER BY d.decided_at DESC NULLS LAST
        LIMIT 1;
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (claim_id,))
            return cur.fetchone()
