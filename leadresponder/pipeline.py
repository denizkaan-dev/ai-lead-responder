"""One lead in, everything out: triage, reply (or draft), log, alert."""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timezone

from . import channels, llm
from .config import ClientConfig, Settings
from .models import Lead

log = logging.getLogger("leadresponder.pipeline")

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def process_lead(client: ClientConfig, lead: Lead, settings: Settings) -> dict:
    result: dict = {"lead_id": lead.lead_id, "client": client.client_id, "errors": []}

    # 1. Triage + draft. If the model fails we still log and alert, so no lead is lost.
    try:
        t = llm.triage(client, lead, settings)
    except Exception as exc:  # noqa: BLE001 - we never want to drop a lead
        log.exception("triage failed")
        result["errors"].append(f"triage: {exc}")
        from .models import Triage
        t = Triage(category="other", urgency=2, name=lead.name, phone=lead.phone,
                   email=lead.email, summary=lead.message[:120])

    reply_to = _pick_email(t.email, lead.email)
    action = "none"

    # 2. Reply to the customer, or hand the draft to the owner in safe mode.
    if t.category == "spam":
        action = "ignored_spam"
    elif not t.reply_text:
        action = "no_draft"
    elif client.safe_mode:
        _safe(result, "telegram_draft", channels.send_telegram, client, settings,
              f"DRAFT for approval ({client.name})\nTo: {reply_to or 'no email given'}\n"
              f"Subject: {t.reply_subject}\n\n{t.reply_text}")
        action = "draft_to_owner"
    elif reply_to:
        ok = _safe(result, "email", channels.send_email, client, settings, reply_to,
                   t.reply_subject or f"Re: your message to {client.name}", t.reply_text,
                   lead.message_id)
        action = "replied" if ok else "reply_failed"
    else:
        action = "no_email_to_reply"

    seconds = round(time.time() - lead.received_at, 1)

    # 3. Log every lead, spam included, so the owner can audit.
    received_iso = datetime.fromtimestamp(lead.received_at, tz=timezone.utc).isoformat(timespec="seconds")
    _safe(result, "sheet", channels.append_row, client, settings, [
        received_iso, lead.lead_id, lead.source, t.category, t.urgency, t.name or lead.name,
        t.phone or lead.phone, reply_to, t.address, t.summary, t.language, action, seconds,
    ])

    # 4. Alert the owner for urgent leads, or when something went wrong.
    if t.urgency >= 3 or result["errors"]:
        header = "URGENT LEAD" if t.urgency >= 3 else "Lead needs a look"
        _safe(result, "telegram_alert", channels.send_telegram, client, settings,
              f"{header} - {client.name}\n{t.name or lead.name or 'Unknown'} {t.phone or lead.phone}\n"
              f"{t.address}\n{t.summary}\nAction: {action}")

    result.update(category=t.category, urgency=t.urgency, language=t.language, action=action,
                  reply_text=t.reply_text, response_seconds=seconds)
    log.info("lead %s -> %s (urgency %s, %s, %.1fs)", lead.lead_id, t.category, t.urgency, action, seconds)
    return result


def _pick_email(*candidates: str) -> str:
    for c in candidates:
        if c and _EMAIL.match(c.strip()):
            return c.strip()
    return ""


def _safe(result: dict, name: str, fn, *args) -> bool:
    """Run one channel; record the failure instead of crashing the whole lead."""
    try:
        fn(*args)
        return True
    except Exception as exc:  # noqa: BLE001
        log.exception("%s failed", name)
        result["errors"].append(f"{name}: {exc}")
        return False
