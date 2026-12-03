import json

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from core.utils import get_client_ip

from .faq import faq_answer
from .groq_client import GroqUnavailable, ask_groq, build_context_block
from .models import ChatMessage, ChatSession
from .ratelimit import allow_request
from .retrieval import describe_filters, known_cities, known_localities, listing_to_dict, parse_query, search_listings, wants_listings

MAX_LEN = 500


def _get_session(request, create=True):
    if not request.session.session_key:
        request.session.save()
    key = request.session.session_key
    user = request.user if request.user.is_authenticated else None
    qs = ChatSession.objects.filter(user=user) if user else ChatSession.objects.filter(user__isnull=True, session_key=key)
    session = qs.order_by("-created_at").first()
    if session is None and create:
        session = ChatSession.objects.create(user=user, session_key=key)
    return session


@require_POST
def chat_message(request):
    try:
        payload = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid request."}, status=400)
    text = payload.get("message", "") if isinstance(payload, dict) else ""
    if not isinstance(text, str) or not text.strip():
        return JsonResponse({"error": "Please type a message."}, status=400)
    text = " ".join(text.split())
    if len(text) > MAX_LEN:
        return JsonResponse({"error": f"Please keep your message under {MAX_LEN} characters."}, status=400)

    rl_key = f"chat:{request.user.pk if request.user.is_authenticated else get_client_ip(request)}"
    if not allow_request(rl_key, settings.CHAT_RATE_LIMIT_PER_MIN):
        return JsonResponse({"error": "You're sending messages too quickly. Please wait a moment and try again."}, status=429)

    session = _get_session(request)
    history = [{"role": m.role, "content": m.content} for m in session.messages.order_by("-id")[:6]][::-1]

    # 1) retrieve REAL listings from the database
    filters = parse_query(text, known_cities(), known_localities())
    search_performed = wants_listings(text, filters)
    listings = [listing_to_dict(p) for p in search_listings(filters)] if search_performed else []
    filters_text = describe_filters(filters)

    # 2) ask Groq with the retrieved context; fall back gracefully on any failure
    source = "ai"
    try:
        reply = ask_groq(history, text, build_context_block(search_performed, filters_text, listings))
    except GroqUnavailable:
        source = "fallback"
        if search_performed:
            if listings:
                reply = f"Here are {len(listings)} matching listing(s) from our database ({filters_text}). Tap a card to see details."
            else:
                reply = f"I couldn't find any available listings matching: {filters_text}. Try a higher budget or a different city."
        else:
            reply = faq_answer(text)

    ChatMessage.objects.create(session=session, role="user", content=text)
    ChatMessage.objects.create(session=session, role="assistant", content=reply, source=source)
    return JsonResponse({"reply": reply, "properties": listings, "source": source})


@require_GET
def chat_history(request):
    session = _get_session(request, create=False)
    if not session:
        return JsonResponse({"messages": []})
    msgs = [{"role": m.role, "content": m.content} for m in session.messages.order_by("-id")[:20]][::-1]
    return JsonResponse({"messages": msgs})
