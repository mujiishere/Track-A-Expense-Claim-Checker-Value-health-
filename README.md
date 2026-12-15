# Expense Claim Checker — Person A slice

This repository contains the deterministic data and decision layer for the hackathon project.

## Setup

```powershell
py -3.10 -m venv .venv
& .venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

For PostgreSQL, run `docker compose up -d postgres`, then apply `sql/schema.sql` with `psql`. Rule tests do not need Docker or an LLM:

```powershell
& .venv\Scripts\python.exe -m pytest
& .venv\Scripts\python.exe -m expense_checker.generate_data
```

Person A owns `expense_checker/rules.py`, `expense_checker/generate_data.py`, `expense_checker/baseline.py`, `sql/schema.sql`, `tests/test_rules.py`, and `DATA.md`. Extraction, retrieval, serving, and language-model behavior remain Person B's scope.
