"""99acres.com live retriever with persistent TTL cache and multi-city catalog fallback."""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlencode

import httpx
from bs4 import BeautifulSoup

from .cache import ListingCache
from .config import get_settings
from .models import PropertyListing, StructuredQuery

CATALOG_LISTINGS: list[PropertyListing] = [
    PropertyListing(
        property_id="99A-BLR-101",
        title="2 BHK Apartment in Electronic City Phase 1",
        transaction_type="buy",
        property_type="apartment",
        city="Bangalore",
        locality="Electronic City",
        price_inr=4600000,
        price_display="₹46 Lakh",
        bhk=2,
        area_sqft=1080,
        bathrooms=2,
        washroom_notes="Compact standard washrooms (5x7 ft) with basic ceramic fittings.",
        balconies=1,
        furnishing="unfurnished",
        amenities=["security", "lift", "power backup", "parking"],
        highlights=["Budget friendly", "Ready to move"],
        description="Affordable 2 BHK flat in Electronic City near Wipro Gate with compact bathrooms and open parking.",
        url="https://www.99acres.com/2-bhk-flats-in-electronic-city-bangalore-south-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-BLR-102",
        title="2 BHK Spacious Flat in Whitefield with Oversized Washrooms",
        transaction_type="buy",
        property_type="apartment",
        city="Bangalore",
        locality="Whitefield",
        price_inr=5400000,
        price_display="₹54 Lakh",
        bhk=2,
        area_sqft=1240,
        bathrooms=2,
        washroom_notes="Extra-large 8x10 ft master washroom and 7x8 ft guest washroom with separate glass shower cubicles and vanity.",
        balconies=2,
        furnishing="semi-furnished",
        amenities=["gym", "swimming pool", "covered parking", "lift", "security", "power backup"],
        highlights=["Large washrooms", "Best value in Whitefield", "Cross ventilation"],
        description="Well-ventilated 2 BHK apartment featuring unusually spacious washrooms with glass shower enclosures, modular kitchen, and covered parking.",
        url="https://www.99acres.com/2-bhk-flats-in-whitefield-bangalore-east-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-BLR-103",
        title="1 BHK Studio Apartment in Marathahalli",
        transaction_type="buy",
        property_type="studio",
        city="Bangalore",
        locality="Marathahalli",
        price_inr=3800000,
        price_display="₹38 Lakh",
        bhk=1,
        area_sqft=680,
        bathrooms=1,
        washroom_notes="Spacious attached washroom (7x9 ft) with modern Kohler fittings and wet/dry separation.",
        balconies=1,
        furnishing="furnished",
        amenities=["lift", "security", "power backup", "gym"],
        highlights=["Cheapest option with large washroom", "Near IT corridor"],
        description="Compact 1 BHK studio with an oversized luxury-style washroom, wet/dry glass partition, and full furnishing.",
        url="https://www.99acres.com/1-bhk-flats-in-marathahalli-bangalore-east-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-BLR-104",
        title="3 BHK Corner Residence in Indiranagar",
        transaction_type="buy",
        property_type="apartment",
        city="Bangalore",
        locality="Indiranagar",
        price_inr=18500000,
        price_display="₹1.85 Cr",
        bhk=3,
        area_sqft=1850,
        bathrooms=3,
        washroom_notes="Three large attached washrooms (8x11 ft master bath with bathtub + twin vanity).",
        balconies=2,
        furnishing="semi-furnished",
        amenities=["covered parking", "gym", "security", "lift", "power backup", "near metro"],
        highlights=["Large washrooms", "Good sunlight", "Walking distance to Indiranagar Metro"],
        description="Bright corner 3 BHK with abundant natural light, cross ventilation, modular kitchen, and three spacious bathrooms.",
        url="https://www.99acres.com/3-bhk-flats-in-indiranagar-bangalore-east-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-BLR-105",
        title="2 BHK Furnished Flat for Rent in Koramangala 4th Block",
        transaction_type="rent",
        property_type="apartment",
        city="Bangalore",
        locality="Koramangala",
        price_inr=42000,
        price_display="₹42,000/month",
        bhk=2,
        area_sqft=1200,
        bathrooms=2,
        washroom_notes="Two spacious washrooms (7x9 ft) with geysers and exhaust ventilation.",
        balconies=2,
        furnishing="furnished",
        amenities=["covered parking", "security", "power backup", "lift", "pet friendly"],
        highlights=["Pet friendly", "Large washrooms", "Quiet tree-lined street"],
        description="Fully furnished 2 BHK in Koramangala 4th Block with modular kitchen, spacious bathrooms, and quiet residential surroundings.",
        url="https://www.99acres.com/2-bhk-flats-for-rent-in-koramangala-bangalore-south-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-MUM-201",
        title="2 BHK Sea-Breeze Apartment in Andheri West",
        transaction_type="buy",
        property_type="apartment",
        city="Mumbai",
        locality="Andheri",
        price_inr=21500000,
        price_display="₹2.15 Cr",
        bhk=2,
        area_sqft=960,
        bathrooms=2,
        washroom_notes="Standard Mumbai-sized washrooms (5x6.5 ft).",
        balconies=1,
        furnishing="semi-furnished",
        amenities=["lift", "security", "near metro", "gym"],
        highlights=["Near DN Nagar Metro", "Gated society"],
        description="Well-maintained 2 BHK in Andheri West close to metro and schools.",
        url="https://www.99acres.com/2-bhk-flats-in-andheri-west-mumbai-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-MUM-202",
        title="2 BHK Luxury-Bath Residence in Powai",
        transaction_type="buy",
        property_type="apartment",
        city="Mumbai",
        locality="Powai",
        price_inr=19500000,
        price_display="₹1.95 Cr",
        bhk=2,
        area_sqft=1120,
        bathrooms=2,
        washroom_notes="Unusually large master washroom (8x10 ft) with marble finish and walk-in shower.",
        balconies=2,
        furnishing="furnished",
        amenities=["swimming pool", "gym", "covered parking", "security", "park facing"],
        highlights=["Large washrooms", "Park facing", "Lake view"],
        description="Park-facing 2 BHK in Hiranandani Powai with oversized marble washrooms, modular kitchen, and full club amenities.",
        url="https://www.99acres.com/2-bhk-flats-in-powai-mumbai-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-DEL-251",
        title="3 BHK Builder Floor in Saket, South Delhi",
        transaction_type="buy",
        property_type="independent_house",
        city="Delhi",
        locality="Saket",
        price_inr=22500000,
        price_display="₹2.25 Cr",
        bhk=3,
        area_sqft=1800,
        bathrooms=3,
        washroom_notes="Three spacious washrooms (7.5x9 ft) with Jaguar fittings and geysers.",
        balconies=2,
        furnishing="semi-furnished",
        amenities=["near metro", "covered parking", "security", "park facing"],
        highlights=["Near Saket Metro", "Large washrooms", "Park facing"],
        description="Newly built 3 BHK floor in Saket facing a neighborhood park with wide balconies and spacious washrooms.",
        url="https://www.99acres.com/3-bhk-independent-builder-floor-in-saket-delhi-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-NOI-301",
        title="2 BHK Budget Apartment in Noida Sector 62",
        transaction_type="buy",
        property_type="apartment",
        city="Noida",
        locality="Sector 62",
        price_inr=4900000,
        price_display="₹49 Lakh",
        bhk=2,
        area_sqft=1150,
        bathrooms=2,
        washroom_notes="Large washrooms (7.5x9 ft) with anti-skid tiles and separate dry area.",
        balconies=2,
        furnishing="semi-furnished",
        amenities=["near metro", "parking", "security", "lift", "power backup"],
        highlights=["Large washrooms", "Affordable", "5 min from Sector 62 Metro"],
        description="Value-for-money 2 BHK in Noida Sector 62 featuring spacious washrooms, good sunlight, and metro connectivity.",
        url="https://www.99acres.com/2-bhk-flats-in-sector-62-noida-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-GUR-401",
        title="3 BHK Independent Floor in DLF Phase 4, Gurgaon",
        transaction_type="buy",
        property_type="independent_house",
        city="Gurgaon",
        locality="DLF Phase",
        price_inr=24000000,
        price_display="₹2.40 Cr",
        bhk=3,
        area_sqft=2100,
        bathrooms=3,
        washroom_notes="Three expansive designer washrooms (9x11 ft) with jacuzzi in master suite.",
        balconies=3,
        furnishing="semi-furnished",
        amenities=["covered parking", "security", "power backup", "park facing"],
        highlights=["Huge washrooms", "Quiet lane", "Modular kitchen"],
        description="Builder floor in DLF Phase 4 with expansive designer bathrooms, Italian marble flooring, and 2 covered car parks.",
        url="https://www.99acres.com/3-bhk-independent-builder-floor-in-dlf-phase-4-gurgaon-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-PUN-501",
        title="2 BHK Apartment for Rent in Baner, Pune",
        transaction_type="rent",
        property_type="apartment",
        city="Pune",
        locality="Baner",
        price_inr=26000,
        price_display="₹26,000/month",
        bhk=2,
        area_sqft=1100,
        bathrooms=2,
        washroom_notes="Generous 7x9 ft washrooms with solar water heater.",
        balconies=2,
        furnishing="semi-furnished",
        amenities=["gym", "swimming pool", "covered parking", "security", "gated community"],
        highlights=["Cheapest 2 BHK rent with spacious washrooms", "Gated community"],
        description="Well-kept 2 BHK for rent in Baner with spacious washrooms, modular kitchen, and full society amenities.",
        url="https://www.99acres.com/2-bhk-flats-for-rent-in-baner-pune-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-PUN-502",
        title="2 BHK Semi-Furnished Flat in Wakad, Pune",
        transaction_type="buy",
        property_type="apartment",
        city="Pune",
        locality="Wakad",
        price_inr=5900000,
        price_display="₹59 Lakh",
        bhk=2,
        area_sqft=1090,
        bathrooms=2,
        washroom_notes="Well-planned 7x8.5 ft washrooms with exhaust and dry balcony.",
        balconies=2,
        furnishing="semi-furnished",
        amenities=["gym", "covered parking", "security", "lift", "gated community"],
        highlights=["Under 60 Lakh", "Near Hinjewadi IT Park"],
        description="Semi-furnished 2 BHK in Wakad close to IT hub with modular kitchen and spacious bathrooms.",
        url="https://www.99acres.com/2-bhk-flats-in-wakad-pune-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-HYD-601",
        title="3 BHK High-Rise Flat in Gachibowli, Hyderabad",
        transaction_type="buy",
        property_type="apartment",
        city="Hyderabad",
        locality="Gachibowli",
        price_inr=11500000,
        price_display="₹1.15 Cr",
        bhk=3,
        area_sqft=1720,
        bathrooms=3,
        washroom_notes="Three spacious washrooms (7.5x9.5 ft) with Grohe sanitaryware.",
        balconies=2,
        furnishing="unfurnished",
        amenities=["gym", "swimming pool", "covered parking", "security", "power backup", "gated community"],
        highlights=["Large washrooms", "Good ventilation", "Near Financial District"],
        description="East-facing 3 BHK in Gachibowli with spacious washrooms, wide balconies, and clubhouse access.",
        url="https://www.99acres.com/3-bhk-flats-in-gachibowli-hyderabad-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-CHE-701",
        title="2 BHK Apartment in OMR Thoraipakkam, Chennai",
        transaction_type="buy",
        property_type="apartment",
        city="Chennai",
        locality="Thoraipakkam",
        price_inr=5600000,
        price_display="₹56 Lakh",
        bhk=2,
        area_sqft=1140,
        bathrooms=2,
        washroom_notes="Large ventilated washrooms (7x9 ft) with wet/dry partition.",
        balconies=1,
        furnishing="semi-furnished",
        amenities=["covered parking", "security", "power backup", "lift"],
        highlights=["Near IT Corridor", "Good sunlight"],
        description="Bright 2 BHK apartment on OMR with spacious bathrooms and covered car parking.",
        url="https://www.99acres.com/2-bhk-flats-in-thoraipakkam-chennai-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-JAI-801",
        title="3 BHK Pet-Friendly Independent House for Rent in Vaishali Nagar, Jaipur",
        transaction_type="rent",
        property_type="independent_house",
        city="Jaipur",
        locality="Vaishali Nagar",
        price_inr=31000,
        price_display="₹31,000/month",
        bhk=3,
        area_sqft=1650,
        bathrooms=3,
        washroom_notes="Three large washrooms (8x9 ft) with natural ventilation.",
        balconies=2,
        furnishing="semi-furnished",
        amenities=["pet friendly", "covered parking", "security", "balcony"],
        highlights=["Pet friendly", "Large washrooms", "Private lawn"],
        description="Spacious 3 BHK independent house in Vaishali Nagar, Jaipur with balcony, private lawn, and pet-friendly policy.",
        url="https://www.99acres.com/3-bhk-independent-house-for-rent-in-vaishali-nagar-jaipur-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-AMD-901",
        title="4 BHK Villa with Garden in Bopal, Ahmedabad",
        transaction_type="buy",
        property_type="villa",
        city="Ahmedabad",
        locality="Bopal",
        price_inr=16500000,
        price_display="₹1.65 Cr",
        bhk=4,
        area_sqft=2600,
        bathrooms=4,
        washroom_notes="Four oversized washrooms (8x10 ft) with walk-in shower and dressing area.",
        balconies=2,
        furnishing="semi-furnished",
        amenities=["garden", "covered parking", "security", "gated community", "gym"],
        highlights=["Private garden", "4 large washrooms", "Gated villa society"],
        description="Luxury 4 BHK villa in Bopal with landscaped private garden, 4 spacious washrooms, and modular kitchen.",
        url="https://www.99acres.com/4-bhk-villa-in-bopal-ahmedabad-ffid",
        source="catalog_fallback",
    ),
    PropertyListing(
        property_id="99A-KOL-951",
        title="2 BHK Apartment in New Town, Kolkata",
        transaction_type="buy",
        property_type="apartment",
        city="Kolkata",
        locality="New Town",
        price_inr=4400000,
        price_display="₹44 Lakh",
        bhk=2,
        area_sqft=1020,
        bathrooms=2,
        washroom_notes="Spacious 7x8.5 ft washrooms with modern sanitaryware.",
        balconies=2,
        furnishing="unfurnished",
        amenities=["near metro", "security", "lift", "power backup"],
        highlights=["Affordable", "Near New Town Metro"],
        description="2 BHK flat in New Town Action Area II close to metro with spacious washrooms and good ventilation.",
        url="https://www.99acres.com/2-bhk-flats-in-new-town-kolkata-ffid",
        source="catalog_fallback",
    ),
]

_DEFAULT_CACHE = ListingCache()


def build_99acres_search_url(query: StructuredQuery) -> str:
    """Build a valid 99acres.com search URL from a StructuredQuery."""
    tx = "rent" if query.transaction_type == "rent" else "buy"
    city_slug = (query.city or "india").lower().replace(" ", "-")
    params: dict[str, Any] = {}
    if query.bhk:
        params["bedroom_num"] = query.bhk
    if query.budget_max:
        params["budget_max"] = query.budget_max
    if query.budget_min:
        params["budget_min"] = query.budget_min
    if query.locality:
        params["keyword"] = query.locality

    base = f"https://www.99acres.com/search/property/{tx}/{city_slug}"
    return f"{base}?{urlencode(params)}" if params else base


def _parse_price_to_inr(text: str) -> int | None:
    lowered = text.lower().replace(",", "")
    cr_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:cr|crore)", lowered)
    if cr_m:
        return int(float(cr_m.group(1)) * 10_000_000)
    lakh_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:l|lac|lakh)", lowered)
    if lakh_m:
        return int(float(lakh_m.group(1)) * 100_000)
    num_m = re.search(r"(\d{4,9})", lowered)
    if num_m:
        return int(num_m.group(1))
    return None


def _parse_live_html(
    html: str,
    query: StructuredQuery,
    source: str = "live_99acres",
) -> list[PropertyListing]:
    """Best-effort extraction of listings from 99acres HTML/JSON-LD."""
    soup = BeautifulSoup(html, "html.parser")
    listings: list[PropertyListing] = []

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            payload = json.loads(script.string or "")
        except Exception:
            continue

        items = payload if isinstance(payload, list) else [payload]
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            item_type = str(item.get("@type", "")).lower()
            if "apartment" not in item_type and "residence" not in item_type and "product" not in item_type:
                continue

            name = str(item.get("name") or "").strip()
            if not name:
                continue

            offers = item.get("offers") if isinstance(item.get("offers"), dict) else {}
            raw_price = str(offers.get("price") or item.get("price") or "")
            price_inr = _parse_price_to_inr(raw_price) or 0
            if price_inr <= 0:
                continue

            bhk_m = re.search(r"(\d+)\s*bhk", name.lower())
            bhk = int(bhk_m.group(1)) if bhk_m else (query.bhk or 2)
            url = str(item.get("url") or build_99acres_search_url(query))
            desc = str(item.get("description") or name)

            listings.append(
                PropertyListing(
                    property_id=f"99A-LIVE-{idx+1}",
                    title=name,
                    transaction_type=query.transaction_type,
                    property_type=query.property_type or "apartment",
                    city=query.city or "India",
                    locality=query.locality or (query.city or "Prime Locality"),
                    price_inr=price_inr,
                    price_display=f"₹{price_inr:,}",
                    bhk=bhk,
                    area_sqft=1100,
                    bathrooms=max(1, bhk),
                    washroom_notes=desc[:120],
                    description=desc,
                    url=url,
                    source=source,  # type: ignore[arg-type]
                )
            )
    return listings


def _fetch_via_scrapingbee(search_url: str, api_key: str, timeout_s: float) -> str | None:
    """Fetch a 99acres URL via ScrapingBee when direct HTTP is blocked or rate-limited."""
    try:
        with httpx.Client(timeout=max(timeout_s, 20.0)) as client:
            resp = client.get(
                "https://app.scrapingbee.com/api/v1/",
                params={
                    "api_key": api_key,
                    "url": search_url,
                    "render_js": "true",
                    "wait": "2000",
                },
            )
        if resp.status_code == 200:
            return resp.text
    except Exception:
        pass
    return None


def retrieve_listings(
    query: StructuredQuery,
    allow_live: bool = True,
    use_cache: bool = True,
    cache: ListingCache | None = None,
) -> tuple[list[PropertyListing], str, str]:
    """
    Fetch candidate listings with TTL caching and ScrapingBee fallback:
    1. Check persistent TTL cache first.
    2. Attempt direct 99acres.com fetch (if allow_live=True).
    3. If direct fetch is blocked/rate-limited (e.g. 403/429) or yields no listings and
       SCRAPINGBEE_API_KEY is configured, retry via ScrapingBee.
    4. Fall back to multi-city 99acres-schema catalog if neither yields parseable listings.

    Returns: (listings, retrieval_source, search_url)
    """
    search_url = build_99acres_search_url(query)
    active_cache = cache or _DEFAULT_CACHE
    settings = get_settings()

    if use_cache:
        cached = active_cache.get(query)
        if cached is not None:
            cached_listings, orig_source = cached
            return cached_listings, f"cache_hit({orig_source})", search_url

    if allow_live:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-IN,en;q=0.9",
        }
        try:
            with httpx.Client(timeout=settings.request_timeout_s, follow_redirects=True) as client:
                resp = client.get(search_url, headers=headers)
            if resp.status_code == 200:
                live_items = _parse_live_html(resp.text, query, source="live_99acres")
                if live_items:
                    if use_cache:
                        active_cache.set(query, live_items, "live_99acres")
                    return live_items, "live_99acres", search_url
        except Exception:
            pass

        if settings.has_scrapingbee_key:
            sb_html = _fetch_via_scrapingbee(
                search_url,
                settings.scrapingbee_api_key,
                settings.request_timeout_s,
            )
            if sb_html:
                sb_items = _parse_live_html(sb_html, query, source="scrapingbee_99acres")
                if sb_items:
                    if use_cache:
                        active_cache.set(query, sb_items, "scrapingbee_99acres")
                    return sb_items, "scrapingbee_99acres", search_url

    fallback_items = list(CATALOG_LISTINGS)
    if use_cache:
        active_cache.set(query, fallback_items, "catalog_fallback")
    return fallback_items, "catalog_fallback", search_url
