# Data Model & Index Rationale

## Store Choice: PostgreSQL 16
PostgreSQL is chosen because expense claim checking requires:
1. **Strict data integrity**: Foreign keys, `NOT NULL`, and `CHECK` constraints (`amount >= 0`, valid categories/decisions/grades).
2. **Cross-claim SQL aggregation**: Daily meal caps use `SUM(amount) OVER (PARTITION BY employee_id, bill_date)` across `bills` and `claims_history`.
3. **Database-enforced duplicate blocking**: Unique composite index on `(vendor, bill_number, bill_date, amount)`.
4. **Built-in Full-Text Search (RAG)**: `tsvector` + GIN index on `policy_rules.tsv` avoids extra vector-DB infrastructure on fresh clones.
5. **ACID transactions**: Writing `claims`, `bills`, `decisions`, and `audit_log` atomically.

## Tables (`db/schema.sql`)
- `employees`: employee metadata and grade (`L1`..`M2`).
- `policy_rules`: policy-as-data (`rule_id`, `category`, `rule_type`, `params` JSONB, `tsv` generated column).
- `claims`: trip metadata and `travel_end_date >= travel_start_date` check.
- `bills`: extracted fields + `raw_extracted` JSONB.
- `decisions`: decision, `primary_rule_id`, `evidence` JSONB, `retrieved_rule_ids`, `model_version`.
- `audit_log`: immutable event trail.
- `claims_history`: 50,000-row benchmark & historical lookup table.

## Named Indexes
1. `idx_claims_history_emp_date` on `claims_history(employee_id, bill_date)` — accelerates daily meal cap & employee history lookups.
2. `idx_bills_unique_duplicate` & `idx_claims_history_unique_duplicate` on `(vendor, bill_number, bill_date, amount)` — enforces duplicate rejection and speeds up duplicate checks.
3. `idx_policy_rules_tsv_gin` on `policy_rules USING GIN (tsv)` — accelerates RAG policy retrieval.
4. `idx_bills_raw_extracted_gin` on `bills USING GIN (raw_extracted)` — supports JSONB audit queries.

Query plan evidence before/after indexing is generated into `docs/query_plans/` via `scripts/run_query_plans.py`.

## Partitioning Design at 50M Rows
At 50 million rows, `claims_history` would be range-partitioned monthly by `bill_date` (`PARTITION BY RANGE (bill_date)`).
- **Speeds up**: Date-bounded employee history scans and archival/drop of old months via partition pruning.
- **Slows down**: Queries lacking `bill_date` predicates (must scan all partitions); global unique duplicate index requires including `bill_date` (the partition key), which our `(vendor, bill_number, bill_date, amount)` composite key already satisfies.
