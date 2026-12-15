# Person A data layer

## Reproduce the data

```powershell
& .venv\Scripts\python.exe -m expense_checker.generate_data --dev 100 --history 50000 --seed 20261214
```

The generator uses only synthetic vendors, employee IDs and dates. The seed is committed in `.env.example`; never use real expense data.

## Decision contract

`evaluate_claim` is deterministic. It returns a decision, the primary rule ID and JSON-compatible evidence. The precedence is `NEEDS MORE INFO`, then `REJECT`, then `APPROVE`; validation failures are returned before policy checks. The language model must not override these results.

## Database and indexes

`sql/schema.sql` defines the six required tables, check constraints, duplicate unique index, category/date index for daily totals, and PostgreSQL full-text index for policy rules. Before claiming an index is useful, run `EXPLAIN (ANALYZE, BUFFERS)` on the daily-cap and category/full-text queries with the generated 50k history loaded.

## B0

`expense_checker.baseline.majority_label` is the majority-class baseline. Evaluation must report its label and accuracy on dev and sealed test splits without tuning on the sealed split.
