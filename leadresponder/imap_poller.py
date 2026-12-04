"""Email (IMAP) intake: not included in this public demo.

Email intake is available in the production version. This stub keeps the same
function signatures so the rest of the app imports and runs unchanged. In the
demo, leads arrive through the webhook only (POST /lead/<client_id>).
"""
from __future__ import annotations

import email.message
import threading

from .config import ClientConfig
from .models import Lead

NOT_INCLUDED = "Email intake is available in the production version."


def start_pollers(clients: list[ClientConfig]) -> list[threading.Thread]:
    """Start an inbox poller for every client with ``imap.enabled: true``.

    No poller can start in the demo. If no client enables IMAP (the default),
    this returns an empty list and the web app starts normally. If a client
    does enable it, startup fails loudly instead of silently ignoring the inbox.
    """
    enabled = [c.client_id for c in clients if c.section("imap").get("enabled")]
    if enabled:
        raise NotImplementedError(f"{NOT_INCLUDED} imap.enabled is set for: {', '.join(enabled)}")
    return []


def _poll_forever(client: ClientConfig) -> None:
    raise NotImplementedError(NOT_INCLUDED)


def _poll_once(client: ClientConfig) -> None:
    raise NotImplementedError(NOT_INCLUDED)


def parse_email(client_id: str, raw: bytes) -> Lead:
    raise NotImplementedError(NOT_INCLUDED)


def _decode(value: str) -> str:
    raise NotImplementedError(NOT_INCLUDED)


def _body_text(msg: email.message.Message) -> str:
    raise NotImplementedError(NOT_INCLUDED)


def _payload(part: email.message.Message) -> str:
    raise NotImplementedError(NOT_INCLUDED)


def _strip_html(html: str) -> str:
    raise NotImplementedError(NOT_INCLUDED)
