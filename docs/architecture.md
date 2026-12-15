# Architecture

```
Bill Text / PDF (pdfplumber)
        │
        ▼
1. Extract (LLMClient: Cache -> Gemini -> Groq -> Ollama -> Regex) -> BillExtraction (Pydantic)
        │
        ▼
2. Validate (src/validators.py: GST regex, currency, date/time, item sum, critical fields)
        │
        ▼
3. Retrieve (src/db.py / src/rag.py: category filter + PostgreSQL FTS on policy_rules.tsv)
        │
        ▼
4. Decide
   ├── Structured rules (src/rule_engine.py + PostgreSQL window SUM & duplicate check)
   └── Judgment rules (LLMClient.evaluate_judgment_rule)
        │
        ▼
5. Aggregate Precedence (missing_critical -> duplicate -> hard_violation -> approval/evidence -> approve)
        │
        ▼
6. Explain & Guardrail (grounded one-line reason, discard unretrieved rule IDs)
        │
        ▼
7. Persist (ACID transaction: employees, claims, bills, decisions, audit_log)
```
