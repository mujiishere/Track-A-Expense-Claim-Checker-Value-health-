-- Stretch: Declarative Range Partitioning by Month on 50k+ Claims History
-- Demonstrates partition pruning in EXPLAIN ANALYZE for date-bounded employee queries.

DROP TABLE IF EXISTS claims_history_part CASCADE;

CREATE TABLE claims_history_part (
    history_id BIGSERIAL,
    employee_id VARCHAR(32) NOT NULL,
    bill_date DATE NOT NULL,
    vendor TEXT NOT NULL,
    bill_number VARCHAR(64) NOT NULL,
    amount NUMERIC(12, 2) NOT NULL CHECK (amount >= 0),
    category VARCHAR(32) NOT NULL CHECK (category IN ('meal', 'cab', 'hotel', 'train')),
    PRIMARY KEY (history_id, bill_date)
) PARTITION BY RANGE (bill_date);

CREATE TABLE claims_history_2025_h1 PARTITION OF claims_history_part
    FOR VALUES FROM ('2025-01-01') TO ('2025-07-01');

CREATE TABLE claims_history_2025_h2 PARTITION OF claims_history_part
    FOR VALUES FROM ('2025-07-01') TO ('2026-01-01');

CREATE TABLE claims_history_2026_h1 PARTITION OF claims_history_part
    FOR VALUES FROM ('2026-01-01') TO ('2026-07-01');

CREATE INDEX idx_part_emp_date ON claims_history_part (employee_id, bill_date);

-- Note: A global unique duplicate index on a partitioned table MUST include the partition key (bill_date):
CREATE UNIQUE INDEX idx_part_unique_duplicate
    ON claims_history_part (vendor, bill_number, bill_date, amount);

INSERT INTO claims_history_part (employee_id, bill_date, vendor, bill_number, amount, category)
SELECT employee_id, bill_date, vendor, bill_number, amount, category
FROM claims_history;

ANALYZE claims_history_part;
