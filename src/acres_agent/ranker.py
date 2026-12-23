"""Hybrid hard-filter + soft-preference ranking engine."""

from __future__ import annotations

from .models import PropertyListing, ScoredListing, StructuredQuery

SOFT_SYNONYMS: dict[str, list[str]] = {
    "large washrooms": [
        "large washroom", "large washrooms", "spacious washroom", "spacious washrooms",
        "oversized washroom", "oversized washrooms", "huge washroom", "huge washrooms",
        "spacious bathroom", "spacious bathrooms", "large bathroom", "large bathrooms",
        "designer washroom", "marble washroom", "8x10", "8x11", "9x11", "7.5x9", "7x9",
        "walk-in shower", "glass shower", "bathtub", "jacuzzi",
    ],
    "good sunlight": ["sunlight", "natural light", "bright", "east-facing", "corner", "cross ventilation"],
    "ventilation": ["ventilation", "ventilated", "cross ventilation", "exhaust", "airy"],
    "quiet": ["quiet", "peaceful", "tree-lined", "gated"],
    "near metro": ["metro", "near metro"],
    "covered parking": ["covered parking", "car park"],
    "pet friendly": ["pet friendly"],
    "park facing": ["park facing", "park-facing", "lake view"],
    "modular kitchen": ["modular kitchen", "large kitchen", "spacious kitchen"],
    "large kitchen": ["large kitchen", "spacious kitchen", "modular kitchen", "big kitchen"],
    "sea facing": ["sea facing", "sea-facing", "sea view", "sea-breeze", "ocean view"],
    "sea facing balcony": ["sea facing", "sea-facing", "sea view", "sea-breeze", "balcony"],
}


def _matches_hard_filters(listing: PropertyListing, query: StructuredQuery) -> bool:
    if listing.transaction_type != query.transaction_type:
        return False
    if query.city:
        c_low = query.city.lower()
        if c_low not in listing.city.lower() and c_low not in listing.locality.lower():
            return False
    if query.locality and query.locality.lower() not in listing.locality.lower():
        return False
    if query.bhk and listing.bhk != query.bhk:
        return False
    if query.property_type and query.property_type.lower() not in listing.property_type.lower():
        return False
    if query.budget_min is not None and listing.price_inr < query.budget_min:
        return False
    if query.budget_max is not None and listing.price_inr > query.budget_max:
        return False
    if query.min_bathrooms is not None and listing.bathrooms < query.min_bathrooms:
        return False
    if query.furnishing and listing.furnishing.lower() != query.furnishing.lower():
        return False
    return True


def _soft_preference_score(listing: PropertyListing, query: StructuredQuery) -> tuple[float, list[str]]:
    searchable = " ".join([
        listing.title,
        listing.washroom_notes,
        listing.description,
        " ".join(listing.highlights),
        " ".join(listing.amenities),
    ]).lower()

    score = 0.0
    reasons: list[str] = []

    for pref in query.soft_preferences:
        pref_low = pref.lower().strip()
        synonyms = SOFT_SYNONYMS.get(pref_low, [pref_low])
        if any(syn in searchable for syn in synonyms):
            score += 35.0
            if "washroom" in pref_low or "bathroom" in pref_low:
                reasons.append(f"Matches '{pref}': {listing.washroom_notes}")
            else:
                reasons.append(f"Matches preference: {pref}")
        elif "washroom" in pref_low or "bathroom" in pref_low:
            # Penalize listings that explicitly note compact/standard washrooms
            if "compact" in searchable or "standard" in searchable:
                score -= 20.0

    for amenity in query.amenities:
        am_low = amenity.lower().strip()
        if any(am_low in a.lower() for a in listing.amenities) or am_low in searchable:
            score += 12.0
            reasons.append(f"Includes amenity: {amenity}")

    return score, reasons


def rank_listings(
    listings: list[PropertyListing],
    query: StructuredQuery,
    top_k: int = 3,
) -> tuple[list[ScoredListing], int]:
    """
    Filter and rank listings according to hard constraints, soft preferences, and sort objective.

    Returns: (top_scored_listings, filtered_count)
    """
    filtered = [item for item in listings if _matches_hard_filters(item, query)]

    # If strict locality/furnishing filter yielded 0, relax locality only if city matched
    if not filtered and query.locality:
        relaxed = query.model_copy(update={"locality": None})
        filtered = [item for item in listings if _matches_hard_filters(item, relaxed)]

    if not filtered:
        return [], 0

    max_price = max(item.price_inr for item in filtered) or 1
    min_price = min(item.price_inr for item in filtered)
    price_span = max(max_price - min_price, 1)

    max_area = max(item.area_sqft for item in filtered) or 1

    scored: list[ScoredListing] = []
    for item in filtered:
        soft_score, reasons = _soft_preference_score(item, query)
        objective_score = 0.0

        if query.sort_by == "price_asc":
            # Cheaper gets up to +50 points
            norm_cheap = 1.0 - ((item.price_inr - min_price) / price_span)
            objective_score = norm_cheap * 50.0
            reasons.append(f"Price-optimized ({item.price_display})")
        elif query.sort_by == "price_desc":
            norm_lux = (item.price_inr - min_price) / price_span
            objective_score = norm_lux * 50.0
        elif query.sort_by == "area_desc":
            objective_score = (item.area_sqft / max_area) * 50.0
            reasons.append(f"Spacious layout ({item.area_sqft} sq.ft)")
        else:
            # Mild value bonus for relevance mode
            objective_score = (1.0 - ((item.price_inr - min_price) / price_span)) * 15.0

        total_score = round(soft_score + objective_score, 2)
        if not reasons:
            reasons.append(f"{item.bhk} BHK in {item.locality}, {item.city} ({item.price_display})")

        scored.append(ScoredListing(listing=item, score=total_score, match_reasons=reasons))

    scored.sort(key=lambda s: (s.score, -s.listing.price_inr), reverse=True)
    return scored[:top_k], len(filtered)
