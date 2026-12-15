# AI Usage Log

## Tools & Agents Used
- **Coding Assistant / Agent**: Google Antigravity (project architecture, SQL schema, pipeline modules, pytest suite, evaluation harness, documentation).
- **Runtime LLM APIs**: Gemini (`gemini-3.5-flash-lite`), Groq (`qwen/qwen3.8-27b`), Ollama (`llama3.2:3b` offline fallback).

## 3 Places Where the AI Was Wrong & How We Caught It

1. **Decision Precedence Bug (Caught during plan review)**
   - *Mistake*: Initial design used `NEEDS MORE INFO > REJECT > APPROVE`, which routed a clearly rejectable bill (alcohol or over-cap) with one minor missing field (like GSTIN) to `needs_more_info` instead of `reject`.
   - *Fix*: Reordered precedence to `missing_critical -> duplicate -> hard_violation -> approval_or_evidence_missing -> approve` and locked it with unit tests in `tests/test_precedence.py`.

2. **Substring Category Bug (`"inn"` inside `"Dinner"`) & PDF Rupee Glyph Corruption (Caught via `pytest` + `evaluate.py`)**
   - *Mistake*: Regex fallback used substring matching (`"inn" in lower`), causing `"Dinner: 950"` to be classified as `"hotel"`; meanwhile `reportlab` rendered Unicode `₹` in Helvetica PDFs as `"n"`, breaking `pdfplumber` amount extraction on 5 dev PDFs (`CLM-0003`..`0013`).
   - *Fix*: Switched keyword checks in `src/llm_client.py` to word-boundary regex (`\b...\b`) and normalized `₹` -> `Rs. ` in `src/pdf_extractor.py`.

3. **`psycopg` v3 Untyped `NULL` Parameter & Stale `Seq Scan` Cost (Caught running live PostgreSQL tests & query plans)**
   - *Mistake*: `retrieve_policy_rules_db` wrote `(%s IS NULL OR category IN (%s, 'general'))` without type casts, raising `IndeterminateDatatype` under `psycopg` v3; `run_query_plans.py` also initially left `SET LOCAL enable_seqscan = off` un-isolated and used `plainto_tsquery` (AND) instead of `websearch_to_tsquery` (OR).
   - *Fix*: Added explicit `::varchar` / `::text` casts in `src/db.py`, wrapped `SET LOCAL` in `BEGIN; ... ROLLBACK;` in `scripts/run_query_plans.py`, and re-verified all 20 tests passing against live PostgreSQL.
