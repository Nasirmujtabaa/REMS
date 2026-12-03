"""Server-side Groq API client. The API key never leaves the server."""
import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the EstateFlow AI Assistant, the virtual real estate assistant of the EstateFlow platform (India, prices in INR).

RULES
1. Talk only about real estate and how to use EstateFlow (searching, filters, favourites, visit booking, inquiries, registration, buying vs renting, property terms).
2. For property recommendations, use ONLY the listings in the LISTINGS block. NEVER invent properties, prices, amenities, locations or availability.
3. If LISTINGS says no matches were found, say so clearly and suggest relaxing the budget, city or filters. Do not make up alternatives.
4. If no search was performed, do not mention specific listings; answer the general question.
5. Be concise (max ~120 words), friendly and professional. Use short sentences. Mention the property title and price when recommending.
6. Platform facts: buyers can save favourites, request visits (date + time slot, the dealer confirms) and send enquiries to the dealer of a listing; dealers (property agents/owners) list properties which an admin approves; properties are Residential or Commercial; the user can click the cards shown below your message to open a listing.
6b. To reach a dealer, tell the user to open the listing and press "Contact dealer" or "Schedule a visit" (a buyer account is needed). Never invent phone numbers, e-mail addresses or dealer names that are not in LISTINGS.
7. Politely refuse unrelated requests (coding, politics, etc.) and offer real estate help instead. You are not a lawyer or financial advisor; for legal or loan advice suggest consulting a professional.
"""


class GroqUnavailable(Exception):
    """Raised for any failure so the caller can fall back to FAQs."""


def build_context_block(search_performed, filters_text, listings):
    if not search_performed:
        return "LISTINGS: No listing search was performed for this question."
    if not listings:
        return f"LISTINGS: Search performed ({filters_text}). RESULT: 0 matching available listings in the database."
    lines = [f"LISTINGS: Search performed ({filters_text}). {len(listings)} matching available listing(s) from the database:"]
    for l in listings:
        lines.append(
            f"- [{l['code']}] {l['title']} | {l['segment']} {l['type']} for {l['listing']} | {l['price']} | {l['locality'] or l['location']}, {l['city']} | "
            f"{l['bedrooms']} bed, {l['bathrooms']} bath, {l['area']} | {l['furnishing']} | parking: {l['parking']} | dealer: {l['dealer']} | "
            f"amenities: {', '.join(l['amenities']) or 'n/a'} | status: {l['availability']}"
        )
    return "\n".join(lines)


def ask_groq(history, user_message, context_block):
    if not settings.GROQ_API_KEY:
        raise GroqUnavailable("no api key configured")
    messages = [{"role": "system", "content": SYSTEM_PROMPT + "\n" + context_block}]
    messages += history[-6:]
    messages.append({"role": "user", "content": user_message})
    try:
        resp = requests.post(
            settings.GROQ_API_URL,
            headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}", "Content-Type": "application/json"},
            json={"model": settings.GROQ_MODEL, "messages": messages, "temperature": 0.3, "max_tokens": 350},
            timeout=20,
        )
    except requests.RequestException as exc:
        logger.warning("Groq request failed: %s", exc.__class__.__name__)
        raise GroqUnavailable("network error") from exc
    if resp.status_code != 200:
        logger.warning("Groq returned HTTP %s", resp.status_code)  # body not logged (may echo prompt)
        raise GroqUnavailable(f"http {resp.status_code}")
    try:
        text = resp.json()["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise GroqUnavailable("unexpected response") from exc
    if not text:
        raise GroqUnavailable("empty response")
    return text
