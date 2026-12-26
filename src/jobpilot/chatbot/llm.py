"""Thin LLM wrapper. Gemini by default; anything with a `generate()` method can be swapped in.

With no API key (or no network) `get_llm()` returns None and the assistant runs in offline mode.
"""

from __future__ import annotations

import json
import re
from typing import Protocol

from .. import config


class LLM(Protocol):
    name: str

    def generate(self, system: str, prompt: str, temperature: float = 0.0) -> str: ...


class GeminiLLM:
    def __init__(self, api_key: str, model: str):
        from google import genai  # imported lazily so offline mode needs no SDK
        from google.genai import types

        self._types = types
        self._client = genai.Client(api_key=api_key)
        self.model = model
        self.name = f"gemini:{model}"

    def generate(self, system: str, prompt: str, temperature: float = 0.0) -> str:
        resp = self._client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=self._types.GenerateContentConfig(system_instruction=system, temperature=temperature),
        )
        return (resp.text or "").strip()


def get_llm() -> LLM | None:
    if not config.GEMINI_API_KEY:
        return None
    try:
        return GeminiLLM(config.GEMINI_API_KEY, config.GEMINI_MODEL)
    except Exception:  # SDK missing or bad key format
        return None


def extract_json(text: str) -> dict:
    """LLMs often wrap JSON in ```json fences or add prose; pull out the first JSON object."""
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        raise ValueError(f"No JSON object in model output: {text[:200]}")
    return json.loads(m.group(0))


def extract_sql(text: str) -> str:
    m = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    return (m.group(1) if m else text).strip().rstrip(";").strip()
