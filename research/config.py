"""Configuration from environment variables.

No secrets are ever hard-coded. Local development reads an optional ``.env``
file (see ``.env.example``); production (Render) reads real env vars.
Only ONE variable is ever needed for the optional LLM node: GOOGLE_API_KEY
(a free-tier Gemini key). Everything else has safe defaults, so the app runs
with zero configuration.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv is optional
    pass


@dataclass
class Settings:
    """Runtime settings, all overridable by environment variable."""

    google_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    max_revisions: int = 1
    request_timeout: int = 15
    max_sources: int = 5
    app_env: str = "development"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            google_api_key=os.getenv("GOOGLE_API_KEY", "").strip(),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
            max_revisions=int(os.getenv("MAX_REVISIONS", "1")),
            request_timeout=int(os.getenv("REQUEST_TIMEOUT", "15")),
            max_sources=int(os.getenv("MAX_SOURCES", "5")),
            app_env=os.getenv("APP_ENV", "development").strip().lower(),
        )

    @property
    def llm_enabled(self) -> bool:
        """True only when a Gemini key is actually configured."""
        return bool(self.google_api_key)


settings = Settings.from_env()
