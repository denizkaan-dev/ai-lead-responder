"""Ask a language model to triage a lead and draft the reply.

Providers: "anthropic", "openai", or "mock" (keyword rules, no API key needed,
for trying the whole pipeline before you have keys).
"""
from __future__ import annotations

import json
import re

import httpx

from .config import ClientConfig, Settings
from .models import Lead, Triage

# Simplified prompt for the public demo.
# The production prompt with industry-specific safety rules is not included.
# Do not answer real customers with this prompt as-is.
SYSTEM_TEMPLATE = """You reply to inbound leads for {name}. Read ONE inquiry and return JSON only.

Business facts (state nothing beyond these):
- Services: {services}
- Hours: {hours}
- Phone: {phone}
- Booking link: {booking_link}
- FAQ:
{faq}

Rules: never invent prices or visit times. If the message sounds urgent or unsafe, tell them to call {phone}.
Reply in the customer's language, in under 90 words, and end with: "{signature}"
Sales pitches and vendors are "spam" with an empty reply_text. Never invent contact details.

Return one JSON object with these keys:
{{"category": "emergency|quote|service_request|existing_customer|spam|other",
 "urgency": 1-3, "name": "", "phone": "", "email": "", "address": "",
 "summary": "", "language": "", "reply_subject": "", "reply_text": ""}}"""

DEFAULT_SIGNATURE = (
    "This reply was sent automatically so you're not kept waiting. "
    "A team member will follow up."
)


def build_system_prompt(client: ClientConfig) -> str:
    b = client.business
    return SYSTEM_TEMPLATE.format(
        name=client.name,
        services=b.get("services", "-"),
        service_area=b.get("service_area", "-"),
        hours=b.get("hours", "-"),
        phone=b.get("phone", "-"),
        booking_link=b.get("booking_link", "-"),
        faq=_indent(b.get("faq", "-")),
        tone_examples=_indent(b.get("tone_examples", "-")),
        signature=b.get("signature", DEFAULT_SIGNATURE),
    )


def triage(client: ClientConfig, lead: Lead, settings: Settings) -> Triage:
    if settings.llm_provider == "mock":
        return _mock(client, lead)

    system = build_system_prompt(client)
    user = lead.as_prompt()
    if settings.llm_provider == "anthropic":
        text = _call_anthropic(system, user, settings)
    elif settings.llm_provider == "openai":
        text = _call_openai(system, user, settings)
    else:
        raise ValueError(f"Unknown LLM_PROVIDER: {settings.llm_provider!r}")
    return Triage.from_dict(parse_json(text))


# --- providers --------------------------------------------------------------

def _require(settings: Settings) -> None:
    if not settings.llm_api_key or not settings.llm_model:
        raise RuntimeError("Set LLM_API_KEY and LLM_MODEL (or use LLM_PROVIDER=mock).")


def _call_anthropic(system: str, user: str, settings: Settings) -> str:
    _require(settings)
    resp = httpx.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": settings.llm_api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": settings.llm_model,
            "max_tokens": 800,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        },
        timeout=30,
    )
    resp.raise_for_status()
    blocks = resp.json().get("content", [])
    return "".join(b.get("text", "") for b in blocks if b.get("type") == "text")


def _call_openai(system: str, user: str, settings: Settings) -> str:
    _require(settings)
    resp = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {settings.llm_api_key}"},
        json={
            "model": settings.llm_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": {"type": "json_object"},
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def parse_json(text: str) -> dict:
    """Models sometimes wrap JSON in ``` fences or add a sentence; recover the object."""
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise ValueError(f"Model did not return JSON: {text[:200]!r}")
        return json.loads(match.group(0))


# --- mock provider (keyword rules) -------------------------------------------

_SPAM = ("rank #1", "seo", "send you a proposal", "backlink", "marketing agency", "leads for your")
_EMERGENCY = ("stopped working", "no heat", "not working tonight", "gas smell", "smell gas",
              "carbon monoxide", "co alarm", "leak", "flooding", "sin calefacción")
_EXISTING = ("invoice", "charged", "you did our", "last visit", "my account", "factura")
_QUOTE = ("replace", "quote", "cost", "estimate", "install", "price", "presupuesto")
_SPANISH = ("hola", "calefacción", "pueden", "gracias", "por favor", "aire acondicionado")
_PHONE = re.compile(r"(\+?\d[\d\-\s().]{6,}\d)")


def _mock(client: ClientConfig, lead: Lead) -> Triage:
    text = lead.message.lower()
    if any(w in text for w in _SPAM):
        category, urgency = "spam", 1
    elif any(w in text for w in _EMERGENCY):
        category, urgency = "emergency", 3
    elif any(w in text for w in _EXISTING):
        category, urgency = "existing_customer", 2
    elif any(w in text for w in _QUOTE):
        category, urgency = "quote", 1
    else:
        category, urgency = "service_request", 2

    language = "es" if any(w in text for w in _SPANISH) else "en"
    phone = lead.phone or (_PHONE.search(lead.message).group(1).strip() if _PHONE.search(lead.message) else "")
    first = (lead.name or "").split(" ")[0]
    b = client.business
    reply = "" if category == "spam" else _mock_reply(category, language, first, b)
    return Triage(
        category=category,
        urgency=urgency,
        name=lead.name,
        phone=phone,
        email=lead.email,
        summary=lead.message.strip().replace("\n", " ")[:120],
        language=language,
        reply_subject="" if category == "spam" else f"Re: your message to {client.name}",
        reply_text=reply,
    )


def _mock_reply(category: str, language: str, first: str, b: dict) -> str:
    phone = b.get("phone", "our office")
    booking = b.get("booking_link", "")
    sig = b.get("signature", DEFAULT_SIGNATURE)
    hello = f"Hi {first}," if first else "Hi there,"
    if language == "es":
        hello = f"Hola {first}," if first else "Hola,"
        body = (f"Gracias por escribirnos. Le llamaremos dentro de una hora hábil para revisar el problema. "
                f"Si prefiere, puede reservar aquí: {booking}. Si es urgente, llame al {phone}.")
        sig = "Esta respuesta se envió automáticamente para que no tenga que esperar. Un miembro del equipo le contactará."
    elif category == "emergency":
        body = (f"I'm sorry you're dealing with this. Please call our 24/7 line at {phone} right now so we can "
                f"get a technician moving. If you smell gas or a CO alarm is sounding, leave the house first "
                f"and call 911 from outside.")
    elif category == "quote":
        body = (f"Thanks for reaching out. We offer free in-home estimates for new installs. "
                f"You can pick a time here: {booking}, or we'll call you within one business hour.")
    elif category == "existing_customer":
        body = "Thanks for letting us know. We'll check your account and call you back within one business hour."
    else:
        body = (f"Thanks for your message. We'll call you back within one business hour, "
                f"or you can book a visit here: {booking}.")
    return f"{hello}\n\n{body}\n\n{sig}"


def _indent(value) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return "\n".join("  " + line for line in text.strip().splitlines())
