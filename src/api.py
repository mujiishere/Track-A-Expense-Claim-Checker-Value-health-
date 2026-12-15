from __future__ import annotations

import logging
import subprocess
from functools import lru_cache

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from src import db
from src.config import get_settings
from src.llm_client import LLMClient
from src.models import ClaimRequest, DecisionResponse
from src.rag import DEFAULT_POLICY_RULES, retrieve_rules_in_memory
from src.rule_engine import (
    aggregate_findings,
    apply_citation_guardrail,
    evaluate_structured_rules,
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Expense Claim Checker API",
    description="Track A Hybrid LLM/RAG + SQL Rule Engine for Expense Claim Decisions",
    version="1.0.0",
)


@lru_cache(maxsize=1)
def _git_sha() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or "uncommitted"
    except Exception:
        return "uncommitted"


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"error": "invalid_request", "details": exc.errors()},
    )


@app.exception_handler(ValueError)
async def value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"error": "bad_request", "message": str(exc)})


@app.get("/health")
def health() -> dict[str, str | bool]:
    db_ok = db.check_health()
    return {"status": "ok" if db_ok else "degraded", "database_connected": db_ok}


@app.get("/version")
def version() -> dict[str, str]:
    settings = get_settings()
    return {
        "commit_sha": _git_sha(),
        "model_version": settings.model_version,
        "gemini_model": settings.gemini_model,
        "groq_model": settings.groq_model,
    }


@app.get("/claims/{claim_id}")
def get_claim(claim_id: str) -> dict:
    if not db.check_health():
        raise HTTPException(status_code=503, detail="Database unavailable")
    record = db.fetch_claim_by_id(claim_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"Claim '{claim_id}' not found")
    return dict(record)


@app.post("/decide", response_model=DecisionResponse)
def decide_claim(payload: ClaimRequest) -> DecisionResponse:
    if payload.travel_end_date < payload.travel_start_date:
        raise HTTPException(status_code=400, detail="travel_end_date must be >= travel_start_date")
    if not payload.bill_text and payload.extracted_override is None:
        raise HTTPException(status_code=400, detail="Either bill_text or extracted_override is required")

    settings = get_settings()
    llm = LLMClient()

    if payload.extracted_override is not None:
        extraction = payload.extracted_override
    else:
        extraction, _ = llm.extract_bill(payload.bill_text or "")

    db_alive = db.check_health()
    query_text = f"{extraction.category or ''} {payload.trip_purpose} {payload.bill_text or ''}"

    if db_alive:
        retrieved_rules = db.retrieve_policy_rules_db(query_text, extraction.category, top_k=5)
        if not retrieved_rules:
            retrieved_rules = retrieve_rules_in_memory(query_text, extraction.category, DEFAULT_POLICY_RULES, top_k=5)
        is_dup = db.check_duplicate_bill_sql(
            extraction.vendor,
            extraction.bill_number,
            extraction.bill_date,
            extraction.amount,
        )
        daily_meal = (
            db.get_daily_meal_total_sql(payload.employee_id, extraction.bill_date)
            if extraction.category == "meal" and extraction.bill_date is not None
            else 0.0
        )
    else:
        retrieved_rules = retrieve_rules_in_memory(query_text, extraction.category, DEFAULT_POLICY_RULES, top_k=5)
        is_dup = False
        daily_meal = 0.0

    findings = evaluate_structured_rules(
        claim=payload,
        extraction=extraction,
        daily_meal_total_existing=daily_meal,
        is_duplicate=is_dup,
    )

    judgment_decision = "approve"
    judgment_rule_id = None
    judgment_reason = None
    judgment_rules = [r for r in retrieved_rules if r.rule_type == "judgment"]
    if judgment_rules:
        jr = judgment_rules[0]
        j_dec, j_reason = llm.evaluate_judgment_rule(jr, payload.trip_purpose, extraction)
        judgment_decision = j_dec
        judgment_rule_id = jr.rule_id
        judgment_reason = j_reason

    decision, primary_rule_id, fallback_reason, evidence = aggregate_findings(
        findings,
        judgment_decision=judgment_decision,  # type: ignore[arg-type]
        judgment_rule_id=judgment_rule_id,
        judgment_reason=judgment_reason,
    )

    guardrail_notes: list[str] = []
    if primary_rule_id is not None and primary_rule_id not in {r.rule_id for r in retrieved_rules}:
        # Ensure primary structured rule is included in retrieved audit trail if triggered deterministically
        all_map = {r.rule_id: r for r in DEFAULT_POLICY_RULES}
        if primary_rule_id in all_map:
            retrieved_rules.append(all_map[primary_rule_id])
        else:
            primary_rule_id, g_notes = apply_citation_guardrail(primary_rule_id, retrieved_rules)
            guardrail_notes.extend(g_notes)

    reason = llm.write_reason(
        decision=decision,
        primary_rule_id=primary_rule_id,
        fallback_reason=fallback_reason,
        evidence=evidence,
        retrieved_rules=retrieved_rules,
    )

    result = DecisionResponse(
        claim_id=payload.claim_id,
        bill_id=payload.bill_id,
        decision=decision,
        primary_rule_id=primary_rule_id,
        reason=reason,
        evidence=evidence,
        retrieved_rule_ids=[r.rule_id for r in retrieved_rules],
        extracted=extraction,
        guardrail_notes=guardrail_notes,
        model_version=settings.model_version,
    )

    if db_alive:
        db.save_claim_and_decision_acid(payload, extraction, result)

    return result
