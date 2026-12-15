"""Evening-before smoke check: verify 1 test call per configured LLM provider (Gemini, Groq, Ollama)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.config import get_settings
from src.llm_client import LLMClient, ProviderCallError


def main() -> None:
    settings = get_settings()
    client = LLMClient()
    prompt = 'Return JSON: {"ok": true}'

    for name, fn, configured in (
        ("gemini", client._call_gemini, bool(settings.gemini_api_key)),
        ("groq", client._call_groq, bool(settings.groq_api_key)),
        ("ollama", client._call_ollama, True),
    ):
        if not configured:
            print(f"[SKIP] {name}: API key not set in .env")
            continue
        try:
            resp = fn(prompt, json_mode=True)
            print(f"[PASS] {name}: {resp.strip()[:80]}")
        except ProviderCallError as exc:
            print(f"[FAIL] {name}: {exc}")


if __name__ == "__main__":
    main()
