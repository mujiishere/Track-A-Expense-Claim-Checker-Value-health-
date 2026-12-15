CREATE TABLE IF NOT EXISTS employee (
  employee_id TEXT PRIMARY KEY,
  department TEXT NOT NULL,
  active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS claim (
  claim_id TEXT PRIMARY KEY,
  employee_id TEXT NOT NULL REFERENCES employee(employee_id),
  submitted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  status TEXT NOT NULL CHECK (status IN ('SUBMITTED', 'DECIDED'))
);

CREATE TABLE IF NOT EXISTS bill (
  bill_id BIGSERIAL PRIMARY KEY,
  claim_id TEXT NOT NULL REFERENCES claim(claim_id),
  employee_id TEXT NOT NULL REFERENCES employee(employee_id),
  vendor TEXT NOT NULL,
  bill_date DATE NOT NULL,
  amount NUMERIC(12,2) NOT NULL CHECK (amount > 0),
  category TEXT NOT NULL CHECK (category IN ('meal', 'cab', 'hotel', 'train')),
  receipt_id TEXT,
  bill_time TIME,
  manager_approved BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS policy_rule (
  rule_id TEXT PRIMARY KEY,
  category TEXT NOT NULL,
  rule_type TEXT NOT NULL CHECK (rule_type IN ('structured', 'judgment')),
  params JSONB NOT NULL DEFAULT '{}'::jsonb,
  rule_text TEXT NOT NULL,
  active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS decision (
  decision_id BIGSERIAL PRIMARY KEY,
  claim_id TEXT NOT NULL REFERENCES claim(claim_id),
  bill_id BIGINT NOT NULL REFERENCES bill(bill_id),
  outcome TEXT NOT NULL CHECK (outcome IN ('APPROVE', 'REJECT', 'NEEDS MORE INFO')),
  primary_rule_id TEXT NOT NULL,
  evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
  retrieved_rule_ids TEXT[] NOT NULL DEFAULT '{}',
  decided_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS claim_history (
  history_id BIGSERIAL PRIMARY KEY,
  employee_id TEXT NOT NULL,
  vendor TEXT NOT NULL,
  bill_date DATE NOT NULL,
  amount NUMERIC(12,2) NOT NULL CHECK (amount > 0),
  category TEXT NOT NULL,
  receipt_id TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_bill_duplicate ON bill (employee_id, vendor, bill_date, amount, COALESCE(receipt_id, ''));
CREATE INDEX IF NOT EXISTS ix_policy_rule_category_active ON policy_rule (category, active);
CREATE INDEX IF NOT EXISTS ix_history_employee_date ON claim_history (employee_id, bill_date);
CREATE INDEX IF NOT EXISTS ix_policy_rule_fts ON policy_rule USING GIN (to_tsvector('english', rule_text));

-- Daily meal cap query used by the rule engine.
SELECT employee_id, bill_date, SUM(amount) AS day_total
FROM bill
WHERE category = 'meal'
GROUP BY employee_id, bill_date;
