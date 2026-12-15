# AI Usage Log

## Tools & Agents Used
- Coding Assistant / Agent: Google Antigravity (used for project scaffolding, schema design, rule engine, tests, and documentation)
- LLM APIs for runtime pipeline: Gemini (`gemini-3.5-flash-lite`), Groq (`qwen/qwen3.8-27b`), Ollama (`llama3.2:3b` offline fallback)

## 3 Places Where the AI Was Wrong & How We Caught It
*(Log real mistakes observed during prep and hackathon day below before final submission)*

1. **Decision Precedence Bug (Caught during plan review)**:
   - *Mistake*: Initial draft used `NEEDS MORE INFO > REJECT > APPROVE`, which caused a clearly rejectable bill (e.g., alcohol or over-cap) with one minor missing field (e.g., GSTIN) to be routed to `needs_more_info` instead of `reject`.
   - *Fix*: Reordered precedence to `missing_critical -> duplicate -> hard_violation -> approval_or_evidence_missing -> approve` and locked it with unit tests in `tests/test_precedence.py`.

2. **Pending Hackathon-Day Entry 2**:
   - *Mistake*: TBD during build/evaluation.
   - *Fix*: TBD.

3. **Pending Hackathon-Day Entry 3**:
   - *Mistake*: TBD during build/evaluation.
   - *Fix*: TBD.
