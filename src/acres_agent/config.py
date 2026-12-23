"""Configuration and Groq client setup."""

from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from groq import Groq

load_dotenv(override=True)

DEFAULT_GUARDRAIL_RESPONSE = (
    "I'm an AI real estate sales assistant for 99acres.com. "
    "I can only help with property searches, pricing, amenities, localities, "
    "and home-buying or renting queries on 99acres. "
    "Please share your property requirements!"
)


class Settings:
    """Application settings loaded from environment variables."""

    def __init__(self) -> None:
        self.groq_api_key: str = os.getenv("GROQ_API_KEY", "").strip()
        self.groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        self.groq_fast_model: str = os.getenv("GROQ_FAST_MODEL", "llama-3.1-8b-instant")
        self.scrapingbee_api_key: str = os.getenv("SCRAPINGBEE_API_KEY", "").strip()
        self.request_timeout_s: float = float(os.getenv("REQUEST_TIMEOUT_S", "8.0"))

    @property
    def has_groq_key(self) -> bool:
        return bool(self.groq_api_key and self.groq_api_key != "your_groq_api_key_here")

    @property
    def has_scrapingbee_key(self) -> bool:
        return bool(self.scrapingbee_api_key and self.scrapingbee_api_key != "your_scrapingbee_api_key_here")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def get_groq_client() -> Groq | None:
    """Return a configured Groq client if an API key is available."""
    settings = get_settings()
    if not settings.has_groq_key:
        return None
    return Groq(api_key=settings.groq_api_key)
