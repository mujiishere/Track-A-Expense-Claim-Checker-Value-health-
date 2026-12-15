from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any

from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from src.config import get_settings
from src.models import BillExtraction, LineItem, PolicyRule
from src.validators import (
    contains_alcohol,
    parse_currency,
    parse_date_flexible,
    parse_time_flexible,
)

logger = logging.getLogger(__name__)


class ProviderCallError(RuntimeError):
    """Raised when an LLM provider call fails transiently or permanently."""


def _cache_key(prefix: str, payload: str) -> str:
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]
    return f"{prefix}:{digest}"


class LLMCache:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._data: dict[str, Any] = {}
        if self.path.exists():
            try:
                self._data = json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self._data = {}

    def get(self, key: str) -> Any | None:
        return self._data.get(key)

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._data, indent=2, default=str), encoding="utf-8")


def regex_extract_bill(bill_text: str) -> BillExtraction:
    """Deterministic regex fallback extractor when LLMs are unavailable or offline."""
    text = bill_text or ""

    vendor_match = re.search(r"(?:Vendor|Merchant|Restaurant|Hotel|From)[ \t]*[:\-][ \t]*([^\r\n]+)", text, re.IGNORECASE)
    bill_no_match = re.search(r"(?:Bill[ \t]*(?:No|Number|#)|Invoice[ \t]*(?:No|#))[ \t]*[:\-][ \t]*([A-Za-z0-9\-/]+)", text, re.IGNORECASE)
    date_match = re.search(r"(?:Date|Bill[ \t]*Date)[ \t]*[:\-][ \t]*([^\r\n]+)", text, re.IGNORECASE)
    time_match = re.search(r"(?:Time|Pickup[ \t]*Time)[ \t]*[:\-][ \t]*([0-9:]+(?:[ \t]*(?:AM|PM))?)", text, re.IGNORECASE)
    amount_match = re.search(
        r"(?:Total|Grand[ \t]*Total|Amount|Net[ \t]*Payable)[ \t]*[:\-]?[ \t]*((?:Rs\.?|INR|₹)?[ \t]*[0-9,]+(?:\.\d+)?[ \t]*k?)",
        text,
        re.IGNORECASE,
    )
    gst_match = re.search(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b", text.upper())
    nights_match = re.search(r"(?:Nights?)[ \t]*[:\-][ \t]*(\d+)", text, re.IGNORECASE)

    lower = text.lower()
    def _has_any(words: tuple[str, ...]) -> bool:
        return any(re.search(rf"\b{re.escape(w)}\b", lower) for w in words)

    category = None
    if _has_any(("hotel", "room", "stay", "check-in", "night", "nights", "suite", "inn", "marriott", "ibis", "taj", "oberoi", "lemon tree", "ginger", "treebo")):
        category = "hotel"
    elif _has_any(("uber", "ola", "cab", "cabs", "taxi", "ride", "pickup", "airport", "blusmart", "meru", "transit")):
        category = "cab"
    elif _has_any(("irctc", "train", "rail", "railway", "pnr", "express", "shatabdi", "rajdhani")):
        category = "train"
    elif _has_any(("meal", "restaurant", "cafe", "food", "dinner", "lunch", "breakfast", "thali", "snacks", "buffet", "dosa", "biryani", "haldiram", "haldirams", "saravana", "udupi", "darshini", "pub", "pasta", "coffee", "beer")):
        category = "meal"

    items: list[LineItem] = []
    for m in re.finditer(r"^\s*[-*]?\s*([A-Za-z0-9 &()]+?)\s*[:\-]\s*((?:Rs\.?|INR|₹)?\s*[0-9,]+(?:\.\d+)?)\s*$", text, re.MULTILINE):
        label = m.group(1).strip()
        if label.lower() in {"vendor", "merchant", "date", "bill date", "time", "total", "grand total", "amount", "gst", "gstin", "bill no", "invoice no", "nights"}:
            continue
        amt = parse_currency(m.group(2))
        if amt is not None:
            items.append(LineItem(description=label, amount=amt))

    vendor = vendor_match.group(1).strip() if vendor_match else None
    bill_number = bill_no_match.group(1).strip() if bill_no_match else None
    bill_date = parse_date_flexible(date_match.group(1).strip()) if date_match else None
    bill_time = parse_time_flexible(time_match.group(1).strip()) if time_match else None
    amount = parse_currency(amount_match.group(1)) if amount_match else None
    gst_number = gst_match.group(1) if gst_match else None
    nights = int(nights_match.group(1)) if nights_match else None
    is_airport = "airport" in lower or "terminal" in lower
    has_alcohol = contains_alcohol([i.description for i in items], raw_text=text)

    return BillExtraction(
        vendor=vendor,
        bill_number=bill_number,
        bill_date=bill_date,
        bill_time=bill_time,
        amount=amount,
        category=category,
        gst_number=gst_number,
        items=items,
        nights=nights,
        is_airport_trip=is_airport,
        has_alcohol=has_alcohol,
    )


class LLMClient:
    """
    Resilient LLM client with tenacity retry, JSON caching, and fallback chain:
    Cache -> Gemini -> Groq -> Ollama -> Regex extractor.
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self.cache = LLMCache(self.settings.llm_cache_path)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=6),
        retry=retry_if_exception_type(ProviderCallError),
        reraise=True,
    )
    def _call_gemini(self, prompt: str, json_mode: bool = True) -> str:
        if not self.settings.gemini_api_key:
            raise ProviderCallError("GEMINI_API_KEY not configured")
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=self.settings.gemini_api_key)
            cfg = types.GenerateContentConfig(
                temperature=self.settings.llm_temperature,
                response_mime_type="application/json" if json_mode else "text/plain",
            )
            resp = client.models.generate_content(
                model=self.settings.gemini_model,
                contents=prompt,
                config=cfg,
            )
            if not resp.text:
                raise ProviderCallError("Empty Gemini response")
            return resp.text
        except Exception as exc:
            raise ProviderCallError(f"Gemini error: {exc}") from exc

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=6),
        retry=retry_if_exception_type(ProviderCallError),
        reraise=True,
    )
    def _call_groq(self, prompt: str, json_mode: bool = True) -> str:
        if not self.settings.groq_api_key:
            raise ProviderCallError("GROQ_API_KEY not configured")
        try:
            from groq import Groq

            client = Groq(api_key=self.settings.groq_api_key)
            kwargs: dict[str, Any] = {
                "model": self.settings.groq_model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": self.settings.llm_temperature,
            }
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            resp = client.chat.completions.create(**kwargs)
            content = resp.choices[0].message.content
            if not content:
                raise ProviderCallError("Empty Groq response")
            return content
        except Exception as exc:
            raise ProviderCallError(f"Groq error: {exc}") from exc

    def _call_ollama(self, prompt: str, json_mode: bool = True) -> str:
        try:
            import httpx
            import ollama

            client = ollama.Client(
                host=self.settings.ollama_base_url,
                timeout=httpx.Timeout(30.0, connect=1.0),
            )
            kwargs: dict[str, Any] = {
                "model": self.settings.ollama_model,
                "prompt": prompt,
                "options": {"temperature": self.settings.llm_temperature},
            }
            if json_mode:
                kwargs["format"] = "json"
            res = client.generate(**kwargs)
            text = res.get("response", "")
            if not text:
                raise ProviderCallError("Empty Ollama response")
            return text
        except Exception as exc:
            raise ProviderCallError(f"Ollama error: {exc}") from exc

    def _call_chain(self, prompt: str, json_mode: bool = True) -> tuple[str, str]:
        for name, fn in (
            ("gemini", self._call_gemini),
            ("groq", self._call_groq),
            ("ollama", self._call_ollama),
        ):
            try:
                return fn(prompt, json_mode=json_mode), name
            except ProviderCallError as exc:
                logger.warning("Provider %s unavailable/failed: %s", name, exc)
        raise ProviderCallError("All LLM providers failed")

    def extract_bill(self, bill_text: str) -> tuple[BillExtraction, str]:
        key = _cache_key("extract", bill_text)
        if self.settings.use_llm_cache:
            cached = self.cache.get(key)
            if cached:
                return BillExtraction.model_validate(cached), "cache"

        prompt = (
            "Extract the expense bill into strict JSON with keys: "
            "vendor (str|null), bill_number (str|null), bill_date (YYYY-MM-DD|null), "
            "bill_time (HH:MM|null), amount (float|null), category ('meal'|'cab'|'hotel'|'train'|null), "
            "gst_number (str|null), items (list of {description, amount}), notes (str|null), "
            "nights (int|null), is_airport_trip (bool), has_alcohol (bool).\n\n"
            f"Bill text:\n{bill_text}"
        )
        try:
            raw, provider = self._call_chain(prompt, json_mode=True)
            data = json.loads(raw)
            if isinstance(data.get("amount"), str):
                data["amount"] = parse_currency(data["amount"])
            if isinstance(data.get("bill_date"), str):
                parsed_d = parse_date_flexible(data["bill_date"])
                data["bill_date"] = parsed_d.isoformat() if parsed_d else None
            if isinstance(data.get("bill_time"), str):
                parsed_t = parse_time_flexible(data["bill_time"])
                data["bill_time"] = parsed_t.strftime("%H:%M:%S") if parsed_t else None
            extraction = BillExtraction.model_validate(data)
            if self.settings.use_llm_cache:
                self.cache.set(key, extraction.model_dump(mode="json"))
            return extraction, provider
        except Exception as exc:
            logger.info("Using deterministic regex fallback for bill extraction (%s)", exc)
            extraction = regex_extract_bill(bill_text)
            if self.settings.use_llm_cache:
                self.cache.set(key, extraction.model_dump(mode="json"))
            return extraction, "regex_fallback"

    def evaluate_judgment_rule(
        self,
        rule: PolicyRule,
        trip_purpose: str,
        extraction: BillExtraction,
    ) -> tuple[str, str]:
        """Evaluate a judgment rule given only that rule's text. Returns ('approve'|'reject'|'needs_more_info', reason)."""
        payload = json.dumps(
            {
                "rule_id": rule.rule_id,
                "rule_text": rule.rule_text,
                "trip_purpose": trip_purpose,
                "category": extraction.category,
                "vendor": extraction.vendor,
                "notes": extraction.notes,
            },
            sort_keys=True,
        )
        key = _cache_key("judgment", payload)
        if self.settings.use_llm_cache:
            cached = self.cache.get(key)
            if cached:
                return cached["decision"], cached["reason"]

        prompt = (
            f"Rule {rule.rule_id}: {rule.rule_text}\n"
            f"Trip purpose: {trip_purpose}\n"
            f"Bill category: {extraction.category}, vendor: {extraction.vendor}, notes: {extraction.notes}\n"
            "Respond ONLY as JSON: {\"decision\": \"approve\"|\"reject\"|\"needs_more_info\", \"reason\": \"one-line reason\"}."
        )
        try:
            raw, _ = self._call_chain(prompt, json_mode=True)
            data = json.loads(raw)
            decision = data.get("decision", "approve")
            if decision not in ("approve", "reject", "needs_more_info"):
                decision = "needs_more_info"
            reason = str(data.get("reason", "Judgment check completed."))
            if self.settings.use_llm_cache:
                self.cache.set(key, {"decision": decision, "reason": reason})
            return decision, reason
        except Exception:
            # Deterministic offline fallback for judgment check
            purpose_lower = (trip_purpose or "").lower()
            notes_lower = (extraction.notes or "").lower()
            if any(w in notes_lower for w in ("personal", "family vacation", "birthday party")):
                return "reject", f"Rejected under {rule.rule_id}: expense appears personal rather than business."
            if not purpose_lower.strip():
                return "needs_more_info", f"Needs more info under {rule.rule_id}: missing trip purpose."
            return "approve", f"Approved under {rule.rule_id}: aligned with stated trip purpose."

    def write_reason(
        self,
        decision: str,
        primary_rule_id: str | None,
        fallback_reason: str,
        evidence: dict[str, Any],
        retrieved_rules: list[PolicyRule],
    ) -> str:
        """Write a concise one-line explanation grounded in retrieved rules and evidence."""
        if not self.settings.gemini_api_key and not self.settings.groq_api_key:
            return fallback_reason

        payload = json.dumps(
            {
                "decision": decision,
                "primary_rule_id": primary_rule_id,
                "fallback_reason": fallback_reason,
                "evidence": evidence,
            },
            sort_keys=True,
            default=str,
        )
        key = _cache_key("reason", payload)
        if self.settings.use_llm_cache:
            cached = self.cache.get(key)
            if cached:
                return str(cached)

        rules_ctx = "\n".join(f"- {r.rule_id}: {r.rule_text}" for r in retrieved_rules)
        prompt = (
            "Write ONE concise sentence explaining this expense claim decision using ONLY the cited rule and evidence.\n"
            f"Decision: {decision}\nPrimary Rule: {primary_rule_id}\nEvidence: {json.dumps(evidence, default=str)}\n"
            f"Retrieved Rules:\n{rules_ctx}\n"
            "Return JSON: {\"reason\": \"...\"}"
        )
        try:
            raw, _ = self._call_chain(prompt, json_mode=True)
            reason = str(json.loads(raw).get("reason", fallback_reason)).strip()
            if self.settings.use_llm_cache:
                self.cache.set(key, reason)
            return reason or fallback_reason
        except Exception:
            return fallback_reason
