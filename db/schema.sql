-- Track A: Expense Claim Checker Schema (PostgreSQL 16)
-- Lean, normalized relational schema with CHECK constraints, FKs, FTS RAG, and explicit indexes.

CREATE TABLE IF NOT EXISTS employees (
    employee_id VARCHAR(32) PRIMARY KEY,
    full_name TEXT NOT NULL,
    grade VARCHAR(16) NOT NULL CHECK (grade IN ('L1', 'L2', 'L3', 'L4', 'M1', 'M2')),
    department TEXT NOT NULL DEFAULT 'Engineering',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS policy_rules (
    rule_id VARCHAR(16) PRIMARY KEY,
    category VARCHAR(32) NOT NULL CHECK (category IN ('meal', 'cab', 'hotel', 'train', 'general')),
    rule_type VARCHAR(16) NOT NULL CHECK (rule_type IN ('structured', 'judgment')),
    title TEXT NOT NULL,
    rule_text TEXT NOT NULL,
    params JSONB NOT NULL DEFAULT '{}'::jsonb,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    -- Generated tsvector column for PostgreSQL full-text search (RAG step)
    tsv tsvector GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(rule_id, '') || ' ' || coalesce(category, '') || ' ' || coalesce(title, '') || ' ' || coalesce(rule_text, ''))
    ) STORED,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS claims (
    claim_id VARCHAR(64) PRIMARY KEY,
    employee_id VARCHAR(32) NOT NULL REFERENCES employees(employee_id),
    trip_purpose TEXT NOT NULL,
    travel_start_date DATE NOT NULL,
    travel_end_date DATE NOT NULL,
    prior_approval_id VARCHAR(64),
    submitted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (travel_end_date >= travel_start_date)
);

CREATE TABLE IF NOT EXISTS bills (
    bill_id VARCHAR(64) PRIMARY KEY,
    claim_id VARCHAR(64) NOT NULL REFERENCES claims(claim_id) ON DELETE CASCADE,
    employee_id VARCHAR(32) NOT NULL REFERENCES employees(employee_id),
    vendor TEXT NOT NULL,
    bill_number VARCHAR(64) NOT NULL,
    bill_date DATE NOT NULL,
    bill_time TIME,
    amount NUMERIC(12, 2) NOT NULL CHECK (amount >= 0),
    category VARCHAR(32) NOT NULL CHECK (category IN ('meal', 'cab', 'hotel', 'train')),
    gst_number VARCHAR(15),
    raw_text TEXT,
    raw_extracted JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS decisions (
    decision_id SERIAL PRIMARY KEY,
    claim_id VARCHAR(64) NOT NULL REFERENCES claims(claim_id) ON DELETE CASCADE,
    bill_id VARCHAR(64) REFERENCES bills(bill_id) ON DELETE CASCADE,
    decision VARCHAR(32) NOT NULL CHECK (decision IN ('approve', 'reject', 'needs_more_info')),
    primary_rule_id VARCHAR(16) REFERENCES policy_rules(rule_id),
    reason TEXT NOT NULL,
    evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
    retrieved_rule_ids TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    model_version VARCHAR(64) NOT NULL,
    decided_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_log (
    audit_id SERIAL PRIMARY KEY,
    claim_id VARCHAR(64) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 50,000+ synthetic historical claims for indexing, duplicate checks, and cross-claim SQL queries
CREATE TABLE IF NOT EXISTS claims_history (
    history_id BIGSERIAL PRIMARY KEY,
    employee_id VARCHAR(32) NOT NULL,
    bill_date DATE NOT NULL,
    vendor TEXT NOT NULL,
    bill_number VARCHAR(64) NOT NULL,
    amount NUMERIC(12, 2) NOT NULL CHECK (amount >= 0),
    category VARCHAR(32) NOT NULL CHECK (category IN ('meal', 'cab', 'hotel', 'train')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Named Indexes (each backed by EXPLAIN ANALYZE in docs/query_plans/)
-- 1. Composite index for employee + date range queries (daily meal cap & history lookups)
CREATE INDEX IF NOT EXISTS idx_claims_history_emp_date
    ON claims_history (employee_id, bill_date);

-- 2. Unique composite index to block duplicate bills at the database level
CREATE UNIQUE INDEX IF NOT EXISTS idx_bills_unique_duplicate
    ON bills (vendor, bill_number, bill_date, amount);

CREATE UNIQUE INDEX IF NOT EXISTS idx_claims_history_unique_duplicate
    ON claims_history (vendor, bill_number, bill_date, amount);

-- 3. GIN index on policy_rules.tsv for fast RAG full-text retrieval
CREATE INDEX IF NOT EXISTS idx_policy_rules_tsv_gin
    ON policy_rules USING GIN (tsv);

-- Stretch: GIN index on raw_extracted JSONB for structured extraction audits
CREATE INDEX IF NOT EXISTS idx_bills_raw_extracted_gin
    ON bills USING GIN (raw_extracted);
