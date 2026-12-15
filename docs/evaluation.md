# Evaluation & Error Analysis

## Reproducible Commands
```powershell
# Reproduces all dev metrics from data/cache/llm_cache.json without requiring an API key
.\.venv\Scripts\python.exe scripts/evaluate.py --split dev

# Final sealed-test run (run once at the end to generate predictions.json)
.\.venv\Scripts\python.exe scripts/evaluate.py --split sealed_test --save-predictions
```

## Dev Results (`data/processed/dev.json`, `n = 80`)

| System | Scope | Decision Accuracy | Notes |
| :--- | :--- | :--- | :--- |
| **B0** (Majority Class: `approve`) | `n = 80` | **0.4875** | Deterministic tie-broken majority baseline |
| **B1** (LLM-only, full policy) | `n = 30` cached/live | **0.8333** | Misses GST regex, item-sum arithmetic, and missing-field precedence |
| **B2** (RAG + LLM, no rule engine) | `n = 30` cached/live | **0.8000** | Drops when RAG omits a rule or LLM confuses `reject` vs `needs_more_info` |
| **Ours** (Hybrid LLM + RAG + SQL/Rules) | `n = 80` | **0.9875** | Rule-citation accuracy: **0.9756** · RAG `recall@5`: **0.9512** |

### Per-Category Accuracy (`Ours`, `n = 80`)
- `meal`: **0.9630** (`26/27`)
- `cab`: **1.0000** (`25/25`)
- `hotel`: **1.0000** (`17/17`)
- `train`: **1.0000** (`11/11`)

### Confusion Matrix (`Ours`, `n = 80`)
- `approve` -> `approve: 39`
- `reject` -> `reject: 23`, `approve: 1`
- `needs_more_info` -> `needs_more_info: 17`

## Real Failure & Disagreement Analysis (Observed Cases)

1. **`CLM-HARD-0103` (`Ours` missed: predicted `approve`, gold `reject / G-5`)** — *Cause*: Lexical RAG (`top_k = 5`) ranked meal/general structured rules ahead of judgment rule `G-5` (`rag_recall_at_5 = 0.9512`), so `G-5` was not retrieved and never evaluated (`"Family birthday party celebration"`). *Status*: Open — fix by always including active `judgment` rules or increasing `top_k`.
2. **`CLM-0014` (`B1` & `B2` failed: `approve`, gold `needs_more_info / G-1`, `Ours` passed)** — *Cause*: LLM baselines failed to strictly validate the 15-character GSTIN regex (`29BADGST123`). *Status*: Fixed in `Ours` via deterministic `GST_REGEX`.
3. **`CLM-0015` (`B1` failed `approve`, `B2` failed `reject`, gold `needs_more_info / G-4`, `Ours` passed)** — *Cause*: `B1` missed line-item arithmetic mismatch (`200 + 100 != 700`), and `B2` picked `reject` instead of `needs_more_info`. *Status*: Fixed in `Ours` via `Decimal` item-sum check.
4. **`CLM-0008` & `CLM-0025` (`B2` failed `reject`, gold `needs_more_info / H-1`, `Ours` passed)** — *Cause*: Without the rule engine, `B2` conflated missing prior approval (`needs_more_info`) with a hard cap violation (`reject`). *Status*: Fixed in `Ours` via explicit precedence order.
5. **`CLM-0021` (`B1` failed `needs_more_info / C-2`, gold `reject / C-1`, `Ours` passed)** — *Cause*: `B1` cited the wrong cab rule (`C-2` fare threshold instead of `C-1` daytime non-airport rejection). *Status*: Fixed in `Ours` via deterministic cab time window check.
6. **`CLM-HARD-0107` (`B1` & `B2` failed `reject`, gold `needs_more_info / C-1`, `Ours` passed)** — *Cause*: Missing cab pickup time should ask for clarification (`needs_more_info`), whereas LLMs rejected outright. *Status*: Fixed in `Ours`.
7. **`CLM-HARD-0109` (`B1` & `B2` failed `approve`, gold `needs_more_info / G-4`, `Ours` passed)** — *Cause*: Bill lacked `bill_number`; LLMs overlooked the missing critical field, while our validator caught it before rules ran. *Status*: Fixed in `Ours`.
8. **Earlier PDF & Regex Bugs Caught During Dev (`CLM-0003`..`0013`, `CLM-HARD-0108`)** — *Cause*: `reportlab` Helvetica font rendered `₹` as `n` inside synthetic PDFs, and substring matching (`'inn'` inside `'Dinner'`) misclassified meal bills as hotels. *Status*: Fixed in `src/pdf_extractor.py` and `src/llm_client.py` (word-boundary regex).
