"""Persistent TTL caching layer for 99acres property retrieval."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from .models import PropertyListing, StructuredQuery


def _default_cache_path() -> Path:
    if os.getenv("VERCEL"):
        return Path("/tmp/.cache/99acres_cache.json")
    return Path(".cache/99acres_cache.json")


class ListingCache:
    """File-backed TTL cache keyed by normalized search criteria."""

    def __init__(self, cache_path: Path | None = None, ttl_seconds: int = 900) -> None:
        self.cache_path = cache_path or _default_cache_path()
        self.ttl_seconds = ttl_seconds

    @staticmethod
    def make_key(query: StructuredQuery) -> str:
        key_obj = {
            "tx": query.transaction_type,
            "city": (query.city or "").strip().lower(),
            "locality": (query.locality or "").strip().lower(),
            "bhk": query.bhk,
            "property_type": (query.property_type or "").strip().lower(),
            "budget_min": query.budget_min,
            "budget_max": query.budget_max,
        }
        raw = json.dumps(key_obj, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def _load_store(self) -> dict[str, dict]:
        if not self.cache_path.exists():
            return {}
        try:
            return json.loads(self.cache_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_store(self, store: dict[str, dict]) -> None:
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    def get(self, query: StructuredQuery) -> tuple[list[PropertyListing], str] | None:
        """Return (listings, original_source) if a non-expired cache entry exists."""
        store = self._load_store()
        key = self.make_key(query)
        entry = store.get(key)
        if not entry:
            return None

        if time.time() - float(entry.get("timestamp", 0)) > self.ttl_seconds:
            return None

        try:
            listings = [PropertyListing.model_validate(item) for item in entry.get("listings", [])]
            return listings, str(entry.get("source", "cache_hit"))
        except Exception:
            return None

    def set(self, query: StructuredQuery, listings: list[PropertyListing], source: str) -> None:
        """Store listings in cache with current timestamp."""
        store = self._load_store()
        key = self.make_key(query)
        store[key] = {
            "timestamp": time.time(),
            "source": source,
            "listings": [item.model_dump() for item in listings],
        }
        self._save_store(store)

    def clear(self) -> None:
        if self.cache_path.exists():
            self.cache_path.unlink()
