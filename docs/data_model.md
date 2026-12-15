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

## Named Indexes & `EXPLAIN (ANALYZE, BUFFERS)` Evidence (50,000 Rows)
Every index in `db/schema.sql` is backed by a captured before/after plan in `docs/query_plans/`:

1. **`idx_claims_history_emp_date` on `claims_history(employee_id, bill_date)`** ([q1 plan](query_plans/q1_emp_date_range_before_after.txt))
   - *Before*: `Seq Scan on claims_history` (`49,980` rows filtered, `582` buffers hit, `1.797 ms`)
   - *After*: `Bitmap Index Scan on idx_claims_history_emp_date` (`21` buffers hit + `1` read, `0.393 ms`)
2. **`idx_claims_history_unique_duplicate` & `idx_bills_unique_duplicate` on `(vendor, bill_number, bill_date, amount)`** ([q2 plan](query_plans/q2_duplicate_lookup_before_after.txt))
   - *Before*: `Seq Scan on claims_history` (`50,000` rows scanned, `582` buffers hit, `1.643 ms`)
   - *After*: `Index Only Scan using idx_claims_history_unique_duplicate` (`Heap Fetches: 0`, `2` hit + `1` read, `0.433 ms`)
3. **`idx_policy_rules_tsv_gin` on `policy_rules USING GIN (tsv)`** ([q3 plan](query_plans/q3_policy_fts_before_after.txt))
   - At 15 policy rows, PostgreSQL chooses `Seq Scan` (`0.038 ms`) by cost; with `enable_seqscan = off`, the planner uses `Bitmap Index Scan on idx_policy_rules_tsv_gin`.

*(Unused speculative indexes such as `idx_bills_raw_extracted_gin` were removed from `db/schema.sql` so no unverified index remains.)*

## Stretch: Declarative Partitioning Design (`db/partition_demo.sql`)
At 50M rows, `claims_history` is range-partitioned by `bill_date` (`PARTITION BY RANGE (bill_date)`).
- **Verified pruning** ([q4 plan](query_plans/q4_partition_pruning.txt)): querying `2025-08-01..2025-08-31` scans **only** `claims_history_2025_h2` (`0.080 ms`, `13` buffers), pruning `2025_h1` and `2026_h1`.
- **Speeds up**: date-bounded employee lookups and dropping old months (`DROP TABLE` partition).
- **Slows down**: queries without `bill_date` predicates (scan all partitions); global unique duplicate indexes must include `bill_date`, which `(vendor, bill_number, bill_date, amount)` already satisfies.
