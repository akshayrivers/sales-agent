"""Core AI Sales Agent orchestrator for 99acres.com."""

from __future__ import annotations

import json
from typing import Any

from .config import DEFAULT_GUARDRAIL_RESPONSE, get_groq_client, get_settings
from .guardrails import evaluate_unstructured_query, validate_structured_input
from .models import (
    AgentResponse,
    DecisionTrace,
    GuardrailResult,
    ScoredListing,
    StructuredQuery,
)
from .ranker import rank_listings
from .retriever import retrieve_listings


def _format_fallback_sales_reply(
    query: StructuredQuery,
    recommendations: list[ScoredListing],
    search_url: str,
) -> str:
    """Deterministic grounded sales response when Groq is unavailable."""
    if not recommendations:
        return (
            "I couldn't find an exact match on 99acres for those filters right now. "
            f"You can also browse directly at {search_url}, or share a slightly wider budget/locality "
            "and I'll find the best options for you!"
        )

    lines = ["Here are the top 99acres property matches tailored to your requirements:\n"]
    for idx, rec in enumerate(recommendations, start=1):
        p = rec.listing
        reasons = "; ".join(rec.match_reasons)
        lines.append(
            f"{idx}. **{p.title}** ({p.city} - {p.locality})\n"
            f"   - Price: {p.price_display} | {p.bhk} BHK | {p.area_sqft} sq.ft | {p.bathrooms} Bath\n"
            f"   - Washrooms: {p.washroom_notes}\n"
            f"   - Why it fits: {reasons}\n"
            f"   - 99acres Link: {p.url}"
        )

    lines.append(
        "\nWould you like me to narrow this down by a specific city/locality, "
        "or help you schedule a site visit for any of these?"
    )
    return "\n".join(lines)


def _generate_sales_reply(
    user_input: str,
    query: StructuredQuery,
    recommendations: list[ScoredListing],
    search_url: str,
    retrieval_source: str = "catalog_fallback",
    total_candidates: int = 0,
    filtered_candidates: int = 0,
    history: list[dict[str, str]] | None = None,
) -> str:
    """Use Groq to synthesize a persuasive, strictly grounded sales response with context-aware follow-up."""
    if not recommendations:
        return _format_fallback_sales_reply(query, recommendations, search_url)

    client = get_groq_client()
    if client is None:
        return _format_fallback_sales_reply(query, recommendations, search_url)

    settings = get_settings()
    candidates_payload = [
        {
            "property_id": r.listing.property_id,
            "title": r.listing.title,
            "city": r.listing.city,
            "locality": r.listing.locality,
            "price": r.listing.price_display,
            "bhk": r.listing.bhk,
            "area_sqft": r.listing.area_sqft,
            "bathrooms": r.listing.bathrooms,
            "washroom_notes": r.listing.washroom_notes,
            "furnishing": r.listing.furnishing,
            "amenities": r.listing.amenities,
            "match_reasons": r.match_reasons,
            "score": r.score,
            "url": r.listing.url,
        }
        for r in recommendations
    ]

    missing_context = [
        field
        for field in ("city", "locality", "bhk", "budget_max", "furnishing")
        if getattr(query, field) is None
    ]

    tool_context = {
        "retrieval_source": retrieval_source,
        "search_url": search_url,
        "total_candidates_scanned": total_candidates,
        "matching_candidates_found": filtered_candidates,
        "parsed_query": query.model_dump(),
        "unspecified_filters": missing_context,
    }

    system_prompt = (
        "You are a warm, consultative AI real estate sales advisor for 99acres.com.\n"
        "Your job is to pitch the best matching properties from the PROVIDED JSON candidates ONLY.\n"
        "Strict rules:\n"
        "1. NEVER invent properties, prices, dimensions, or URLs not present in the candidates JSON.\n"
        "2. Directly address the user's priorities (e.g., cheapest price, large washrooms, locality, budget).\n"
        "3. Highlight the top #1 recommendation clearly with its exact price, washroom details, and clickable markdown link "
        "([View on 99acres](url)), then briefly mention the alternatives.\n"
        "4. End with ONE natural, specific, non-generic follow-up question tailored to the conversation history, "
        "the tool_context (especially `unspecified_filters` and `matching_candidates_found`), and the user's intent "
        "(for example: if city is missing, ask which city/area they prefer; if city & budget are already known, ask about "
        "preferred locality, commute/metro needs, possession timeline, or scheduling a visit—never repeat a question they already answered).\n"
        "5. Format cleanly in Markdown (bold headings, concise bullet points)."
    )

    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if history:
        for turn in history[-6:]:
            role = turn.get("role")
            content = turn.get("content")
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})

    user_prompt = (
        f"Current user request: {user_input}\n"
        f"Tool & pipeline context:\n{json.dumps(tool_context, ensure_ascii=False, indent=2)}\n"
        f"Ranked 99acres candidates:\n{json.dumps(candidates_payload, ensure_ascii=False, indent=2)}"
    )
    messages.append({"role": "user", "content": user_prompt})

    try:
        completion = client.chat.completions.create(
            model=settings.groq_model,
            messages=messages,  # type: ignore[arg-type]
            temperature=0.5,
        )
        content = (completion.choices[0].message.content or "").strip()
        return content if content else _format_fallback_sales_reply(query, recommendations, search_url)
    except Exception:
        return _format_fallback_sales_reply(query, recommendations, search_url)


class AcresSalesAgent:
    """AI Sales Agent supporting unstructured & structured requests with strict guardrails."""

    def __init__(self, allow_live: bool = True, top_k: int = 3) -> None:
        self.allow_live = allow_live
        self.top_k = top_k

    def _run_pipeline(
        self,
        input_mode: str,
        raw_input_label: str,
        guardrail: GuardrailResult,
        parsed_query: StructuredQuery | None,
        history: list[dict[str, str]] | None = None,
    ) -> AgentResponse:
        if not guardrail.allowed or parsed_query is None:
            return AgentResponse(
                guardrail_triggered=True,
                reply=DEFAULT_GUARDRAIL_RESPONSE,
                recommendations=[],
                trace=DecisionTrace(
                    input_mode=input_mode,  # type: ignore[arg-type]
                    guardrail=guardrail,
                    parsed_query=None,
                    retrieval_source="blocked_by_guardrail",
                ),
            )

        candidates, retrieval_source, search_url = retrieve_listings(
            parsed_query, allow_live=self.allow_live
        )
        ranked, filtered_count = rank_listings(candidates, parsed_query, top_k=self.top_k)
        reply = _generate_sales_reply(
            raw_input_label,
            parsed_query,
            ranked,
            search_url,
            retrieval_source=retrieval_source,
            total_candidates=len(candidates),
            filtered_candidates=filtered_count,
            history=history,
        )

        return AgentResponse(
            guardrail_triggered=False,
            reply=reply,
            recommendations=ranked,
            trace=DecisionTrace(
                input_mode=input_mode,  # type: ignore[arg-type]
                guardrail=guardrail,
                parsed_query=parsed_query,
                retrieval_source=retrieval_source,
                total_candidates=len(candidates),
                filtered_candidates=filtered_count,
                top_scores=[
                    {
                        "property_id": r.listing.property_id,
                        "price": r.listing.price_display,
                        "score": r.score,
                        "reasons": r.match_reasons,
                    }
                    for r in ranked
                ],
            ),
        )

    def handle_unstructured(
        self,
        query: str,
        history: list[dict[str, str]] | None = None,
        previous_query: StructuredQuery | None = None,
    ) -> AgentResponse:
        """Process a natural-language user request, preserving prior-turn criteria if given."""
        guardrail, parsed_query = evaluate_unstructured_query(
            query, previous_query=previous_query, history=history
        )
        return self._run_pipeline("unstructured", query, guardrail, parsed_query, history=history)

    def handle_structured(
        self,
        payload: dict[str, Any],
        history: list[dict[str, str]] | None = None,
        previous_query: StructuredQuery | None = None,
    ) -> AgentResponse:
        """Process a structured JSON property search request."""
        from .guardrails import merge_queries

        guardrail, parsed_query = validate_structured_input(payload)
        if guardrail.allowed and parsed_query is not None and previous_query is not None:
            parsed_query = merge_queries(previous_query, parsed_query)
        return self._run_pipeline(
            "structured",
            json.dumps(payload, ensure_ascii=False),
            guardrail,
            parsed_query,
            history=history,
        )
