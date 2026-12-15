# Evaluation & Error Analysis

Run evaluation on the dev split:
```powershell
.\.venv\Scripts\python.exe scripts/evaluate.py --split dev
```

Run final sealed-test evaluation (run **once** at the end to generate `predictions.json`):
```powershell
.\.venv\Scripts\python.exe scripts/evaluate.py --split sealed_test --save-predictions
```

## Metrics Tracked
- **Decision Accuracy** (`B0` majority baseline, `B1` LLM-only, `B2` RAG+LLM, `Ours` hybrid)
- **Rule-Citation Accuracy**
- **Per-Category Accuracy** (`meal`, `cab`, `hotel`, `train`)
- **Confusion Matrix**
- **Error Analysis**: Document 8–10 real failure cases (extraction errors, ambiguous bills, rule edge cases) with root cause and fix status here on hackathon day.
