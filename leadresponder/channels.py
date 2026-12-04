"""Outbound channels: email reply (SMTP), Google Sheets log, Telegram alert.

With DRY_RUN=1 every channel prints what it would do instead of doing it.
"""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

import httpx

from .config import ClientConfig, Settings

log = logging.getLogger("leadresponder.channels")

SHEET_HEADER = [
    "received_at", "lead_id", "source", "category", "urgency", "name", "phone", "email",
    "address", "summary", "language", "action", "response_seconds",
]


def send_email(client: ClientConfig, settings: Settings, to: str, subject: str, body: str,
               in_reply_to: str = "") -> None:
    smtp = client.section("smtp")
    from_addr = smtp.get("from_address", "")
    msg = EmailMessage()
    msg["From"] = formataddr((smtp.get("from_name", client.name), from_addr))
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain=from_addr.split("@")[-1] if "@" in from_addr else None)
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    msg.set_content(body)

    if settings.dry_run or not smtp.get("host"):
        log.info("[DRY RUN] email to %s | %s\n%s", to, subject, body)
        return

    host, port = smtp["host"], int(smtp.get("port", 587))
    password = client.secret("smtp")
    context = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=context, timeout=20) as server:
            server.login(smtp["username"], password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.starttls(context=context)
            server.login(smtp["username"], password)
            server.send_message(msg)


def append_row(client: ClientConfig, settings: Settings, row: list) -> None:
    sheet_id = client.section("sheets").get("spreadsheet_id", "")
    if settings.dry_run or not sheet_id:
        log.info("[DRY RUN] sheet row: %s", dict(zip(SHEET_HEADER, row)))
        return

    import gspread  # imported lazily so dry runs don't need it

    gc = gspread.service_account(filename=settings.google_service_account_file)
    worksheet = gc.open_by_key(sheet_id).sheet1
    if not worksheet.row_values(1):
        worksheet.append_row(SHEET_HEADER)
    worksheet.append_row(row, value_input_option="USER_ENTERED")


def send_telegram(client: ClientConfig, settings: Settings, text: str) -> None:
    chat_id = client.section("telegram").get("chat_id", "")
    if settings.dry_run or not chat_id or not settings.telegram_bot_token:
        log.info("[DRY RUN] telegram to %s:\n%s", chat_id or "(no chat_id)", text)
        return
    resp = httpx.post(
        f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
        json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
        timeout=15,
    )
    resp.raise_for_status()
