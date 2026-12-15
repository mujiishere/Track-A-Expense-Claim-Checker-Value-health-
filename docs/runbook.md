# Runbook

## Set Up
1. `Copy-Item .env.example .env` and fill in `GEMINI_API_KEY` / `GROQ_API_KEY` (optional if using cache/regex fallback).
2. `python -m venv .venv` and `.\.venv\Scripts\pip.exe install -r requirements.txt`.
3. `docker compose up -d` to launch PostgreSQL 16 (`db/schema.sql` auto-initializes on first start).

## Seed & Verify
1. `.\.venv\Scripts\python.exe scripts/generate_data.py`
2. `.\.venv\Scripts\python.exe scripts/split_data.py`
3. `.\.venv\Scripts\python.exe scripts/load_db.py`
4. `.\.venv\Scripts\python.exe scripts/test_providers.py` (evening-before check for Gemini/Groq/Ollama)

## Run & Test
- Tests: `.\.venv\Scripts\pytest.exe -v`
- API server: `.\.venv\Scripts\python.exe -m uvicorn src.api:app --host 0.0.0.0 --port 8000`
- Query plans: `.\.venv\Scripts\python.exe scripts/run_query_plans.py`

## Troubleshoot
- **API `/health` shows `database_connected: false`**: Verify Docker Desktop is running and `docker compose ps` shows `expense_claims_db` healthy.
- **LLM rate limit / quota error**: Pipeline automatically retries with `tenacity` and falls back `Gemini -> Groq -> Ollama -> regex`.
