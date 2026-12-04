"""Plain data objects passed through the pipeline."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field


@dataclass
class Lead:
    client_id: str
    message: str
    name: str = ""
    email: str = ""
    phone: str = ""
    subject: str = ""
    source: str = "webhook"            # webhook | email
    message_id: str = ""               # for threading email replies
    received_at: float = field(default_factory=time.time)
    lead_id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    def as_prompt(self) -> str:
        parts = [
            f"Source: {self.source}",
            f"Name field: {self.name or '-'}",
            f"Email field: {self.email or '-'}",
            f"Phone field: {self.phone or '-'}",
        ]
        if self.subject:
            parts.append(f"Subject: {self.subject}")
        parts.append("Message:\n" + self.message.strip())
        return "\n".join(parts)


CATEGORIES = ("emergency", "quote", "service_request", "existing_customer", "spam", "other")


@dataclass
class Triage:
    """What the AI decided about one lead."""

    category: str = "other"
    urgency: int = 1                   # 1 normal, 2 soon, 3 urgent
    name: str = ""
    phone: str = ""
    email: str = ""
    address: str = ""
    summary: str = ""
    language: str = "en"
    reply_subject: str = ""
    reply_text: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> "Triage":
        category = str(data.get("category", "other")).strip().lower()
        if category not in CATEGORIES:
            category = "other"
        try:
            urgency = int(data.get("urgency", 1))
        except (TypeError, ValueError):
            urgency = 1
        return cls(
            category=category,
            urgency=min(max(urgency, 1), 3),
            name=str(data.get("name", "") or ""),
            phone=str(data.get("phone", "") or ""),
            email=str(data.get("email", "") or ""),
            address=str(data.get("address", "") or ""),
            summary=str(data.get("summary", "") or "")[:300],
            language=str(data.get("language", "en") or "en")[:5],
            reply_subject=str(data.get("reply_subject", "") or ""),
            reply_text=str(data.get("reply_text", "") or ""),
        )
