"""Pydantic models for structured/unstructured queries, guardrails, listings, and traces."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class StructuredQuery(BaseModel):
    """Normalized property search request supporting both structured and parsed unstructured inputs."""

    transaction_type: Literal["buy", "rent"] = "buy"
    city: str | None = None
    locality: str | None = None
    bhk: int | None = Field(default=None, ge=1, le=10)
    property_type: str | None = None
    budget_min: int | None = Field(default=None, ge=0)
    budget_max: int | None = Field(default=None, ge=0)
    min_bathrooms: int | None = Field(default=None, ge=1, le=10)
    furnishing: Literal["furnished", "semi-furnished", "unfurnished"] | None = None
    amenities: list[str] = Field(default_factory=list)
    soft_preferences: list[str] = Field(default_factory=list)
    sort_by: Literal["relevance", "price_asc", "price_desc", "area_desc"] = "relevance"


class GuardrailResult(BaseModel):
    """Outcome of the multi-stage guardrail check."""

    allowed: bool
    reason: str
    stage: Literal["heuristic", "llm", "structured_validation"]
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class PropertyListing(BaseModel):
    """Canonical 99acres property listing representation."""

    property_id: str
    title: str
    transaction_type: Literal["buy", "rent"] = "buy"
    property_type: str = "apartment"
    city: str
    locality: str
    price_inr: int
    price_display: str
    bhk: int
    area_sqft: int
    bathrooms: int
    washroom_notes: str = ""
    balconies: int = 1
    furnishing: str = "semi-furnished"
    amenities: list[str] = Field(default_factory=list)
    highlights: list[str] = Field(default_factory=list)
    description: str = ""
    url: str
    source: Literal["live_99acres", "scrapingbee_99acres", "catalog_fallback"] = "catalog_fallback"


class ScoredListing(BaseModel):
    """A listing paired with its ranking score and match explanations."""

    listing: PropertyListing
    score: float
    match_reasons: list[str] = Field(default_factory=list)


class DecisionTrace(BaseModel):
    """Explainability trace for the agent's pipeline."""

    input_mode: Literal["unstructured", "structured"]
    guardrail: GuardrailResult
    parsed_query: StructuredQuery | None = None
    retrieval_source: str = "none"
    total_candidates: int = 0
    filtered_candidates: int = 0
    top_scores: list[dict[str, Any]] = Field(default_factory=list)


class AgentResponse(BaseModel):
    """Final response returned by the AI sales agent."""

    guardrail_triggered: bool
    reply: str
    recommendations: list[ScoredListing] = Field(default_factory=list)
    trace: DecisionTrace
