"""OPTIONAL Gemini LLM node (Google AI Studio free tier).

Used only when ``GOOGLE_API_KEY`` is set. The client talks to the Gemini REST
API with plain ``requests`` — no extra SDK dependency — and fails *softly*:
any error (missing key, bad key, quota, timeout, unexpected response) returns
``None`` and the pipeline falls back to the deterministic agents. Nothing in
this module is ever called with a key that does not exist, and the key is
never logged or returned to the client.
"""

from __future__ import annotations

import requests

from research.config import Settings

GENERATE_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


class GeminiClient:
    """Thin wrapper around Gemini ``generateContent``."""

    def __init__(self, settings: Settings) -> None:
        self._key = settings.google_api_key
        self._model = settings.gemini_model
        self._timeout = settings.request_timeout + 15

    @property
    def available(self) -> bool:
        return bool(self._key)

    def generate(self, prompt: str, max_tokens: int = 1200) -> str | None:
        """Return the model's text, or ``None`` on any failure."""
        if not self.available:
            return None
        try:
            resp = requests.post(
                GENERATE_URL.format(model=self._model),
                headers={
                    "x-goog-api-key": self._key,
                    "Content-Type": "application/json",
                },
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 0.3,
                        "maxOutputTokens": max_tokens,
                    },
                },
                timeout=self._timeout,
            )
            resp.raise_for_status()
            candidates = resp.json().get("candidates", [])
            if not candidates:
                return None
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(part.get("text", "") for part in parts).strip()
            return text or None
        except Exception:
            return None
