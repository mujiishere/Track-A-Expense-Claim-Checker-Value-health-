# Track A: Expense Claim Checker (Hybrid LLM / RAG + SQL Rule Engine)

An automated finance-claim reviewer that extracts fields from expense bills (text or PDF), retrieves relevant policy rules via PostgreSQL full-text search, enforces structured & cross-claim rules in SQL and deterministic code, and explains every decision with cited policy rule IDs.

## Approach

1. **Extract**: LLM (`Gemini -> Groq -> Ollama -> regex fallback`, cached to JSON for key-free reproducibility) parses raw bill text/PDF into a strict Pydantic `BillExtraction` schema.
2. **Validate**: Deterministic validators check GSTIN format (`^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$`), messy currency formats (`Rs. 1,250.00`, `INR1250`, `₹1.2k`), flexible date/time formats, and item-to-total arithmetic.
3. **Retrieve (RAG)**: Category-filtered PostgreSQL full-text search (`policy_rules.tsv` with GIN index) ranks and fetches the top 4–5 policy rules.
4. **Decide**: Structured rules (daily ₹800 meal cap via SQL `SUM() OVER (PARTITION BY employee_id, bill_date)`, duplicate composite unique index, cab time/airport checks, hotel/train caps, alcohol, travel dates) are evaluated deterministically; judgment rules are evaluated by the LLM given only that rule's text.
5. **Aggregate (Decision Precedence)**:
   1. Missing critical field → `needs_more_info`
   2. Duplicate bill → `reject` (`G-3`)
   3. Hard violation → `reject` (with primary `rule_id`)
   4. Approval or evidence missing → `needs_more_info`
   5. Otherwise → `approve`
6. **Explain & Save**: One-line explanation citing only retrieved rules and evidence numbers, written with an audit record in one ACID PostgreSQL transaction.

## Quickstart (Fresh Clone)

### 1. Prerequisites
- Python 3.10+
- Docker Desktop (for PostgreSQL 16) or local PostgreSQL 16

### 2. Setup Environment
```powershell
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
```

### 3. Start PostgreSQL & Seed Data
```powershell
docker compose up -d
.\.venv\Scripts\python.exe scripts/generate_data.py
.\.venv\Scripts\python.exe scripts/split_data.py
.\.venv\Scripts\python.exe scripts/load_db.py
```

### 4. Run Tests, Query Plans, Evaluation & API
```powershell
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\python.exe scripts/run_query_plans.py
.\.venv\Scripts\python.exe scripts/evaluate.py --split dev
.\.venv\Scripts\python.exe -m uvicorn src.api:app --host 0.0.0.0 --port 8000 --reload
```
*(Or use `make setup`, `make db-up`, `make seed`, `make test`, `make eval`, `make run` if GNU Make is installed.)*

## API Endpoints
- `POST /decide` — Evaluate a claim and bill against policy
- `GET /claims/{claim_id}` — Fetch persisted claim and latest decision
- `GET /health` — Service and database connectivity status
- `GET /version` — Git commit SHA and configured model version
- `GET /docs` — Interactive OpenAPI documentation

## Documentation
- [Data Documentation](DATA.md)
- [Architecture](docs/architecture.md)
- [Data Model & Index Rationale](docs/data_model.md)
- [API Reference](docs/api_reference.md)
- [Evaluation & Error Analysis](docs/evaluation.md)
- [Runbook](docs/runbook.md)
- [Known Limitations](docs/limitations.md)
- [AI Usage Log](AI_USAGE.md)
